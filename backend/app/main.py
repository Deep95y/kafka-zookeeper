import base64
import os
import uuid
import logging
from typing import Generator

from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse

from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Video
from .crypto import get_or_generate_key
from .kafka_utils import produce_chunks, consume_chunks

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Innovator Video Encrypt + Kafka Stream")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Ensure tables
Base.metadata.create_all(bind=engine)


DATA_DIR = os.getenv("DATA_DIR", "/data")
os.makedirs(DATA_DIR, exist_ok=True)


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...), db: Session = Depends(get_db)):
    key = get_or_generate_key()
    iv = os.urandom(16)

    # Paths
    video_id = str(uuid.uuid4())
    storage_path = os.path.join(DATA_DIR, f"{video_id}.enc")

    # Encrypt while streaming from upload to disk and compute HMAC
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import hashes, hmac

    cipher = Cipher(algorithms.AES(key), modes.CTR(iv), backend=default_backend())
    encryptor = cipher.encryptor()
    h = hmac.HMAC(key, hashes.SHA256())

    try:
        with open(storage_path, "wb") as out_f:
            while True:
                chunk = await file.read(64 * 1024)
                if not chunk:
                    break
                encrypted = encryptor.update(chunk)
                h.update(encrypted)
                out_f.write(encrypted)
            tail = encryptor.finalize()
            if tail:
                h.update(tail)
                out_f.write(tail)
        file_hmac = h.finalize()
    finally:
        await file.close()

    video = Video(
        filename=file.filename,
        mimetype=file.content_type or "application/octet-stream",
        storage_path=storage_path,
        iv_hex=iv.hex(),
        hmac_hex=file_hmac.hex(),
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    return {"id": video.id, "filename": video.filename}


@app.get("/api/videos")
def list_videos(db: Session = Depends(get_db)):
    items = db.query(Video).order_by(Video.id.desc()).all()
    return [{"id": v.id, "filename": v.filename, "mimetype": v.mimetype} for v in items]


@app.get("/api/stream/{video_id}")
def stream_video(video_id: int, db: Session = Depends(get_db)):
    import logging
    logger = logging.getLogger(__name__)
    
    # Load metadata
    video: Video | None = db.query(Video).filter(Video.id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    if not os.path.exists(video.storage_path):
        raise HTTPException(status_code=404, detail="Video file not found on disk")

    try:
        key = get_or_generate_key()
        iv = bytes.fromhex(video.iv_hex)
        expected_hmac = bytes.fromhex(video.hmac_hex)
    except Exception as e:
        logger.error(f"Error getting encryption key: {e}")
        raise HTTPException(status_code=500, detail=f"Error initializing decryption: {str(e)}")

    # Define topic and group ids
    topic = f"video-stream-{video_id}"
    group_id = f"consumer-{uuid.uuid4()}"

    # Producer: read encrypted file, send chunks to Kafka
    def encrypted_chunks() -> Generator[bytes, None, None]:
        try:
            with open(video.storage_path, "rb") as f:
                chunk_count = 0
                while True:
                    chunk = f.read(64 * 1024)
                    if not chunk:
                        break
                    chunk_count += 1
                    yield chunk
                logger.info(f"Produced {chunk_count} chunks to Kafka topic {topic}")
        except Exception as e:
            logger.error(f"Error reading file {video.storage_path}: {e}")
            raise

    # Produce in foreground before starting consumption (simple flow)
    try:
        logger.info(f"Starting to produce chunks to topic {topic}")
        produce_chunks(topic, encrypted_chunks())
        logger.info(f"Finished producing chunks to topic {topic}")
    except Exception as e:
        logger.error(f"Error producing to Kafka: {e}")
        raise HTTPException(status_code=500, detail=f"Error producing to Kafka: {str(e)}")

    # Consume from Kafka and decrypt while streaming to client
    def decrypted_stream() -> Generator[bytes, None, None]:
        from .crypto import decrypt_stream_ctr_verify

        try:
            logger.info(f"Starting to consume from topic {topic} with group {group_id}")
            encrypted_stream = consume_chunks(topic, group_id)
            chunk_count = 0
            for plain in decrypt_stream_ctr_verify(key, iv, expected_hmac, encrypted_stream):
                chunk_count += 1
                yield plain
            logger.info(f"Finished streaming {chunk_count} decrypted chunks")
        except Exception as e:
            logger.error(f"Error streaming video: {e}", exc_info=True)
            # Can't raise HTTPException here as we're in a generator
            # The error will be visible in logs and the stream will just stop
            raise

    return StreamingResponse(
        decrypted_stream(),
        media_type=video.mimetype or "video/mp4",
        headers={
            "Accept-Ranges": "bytes",
            "Content-Disposition": f'inline; filename="{video.filename}"',
            "Cache-Control": "no-cache",
        }
    )


@app.delete("/api/videos/{video_id}")
def delete_video(video_id: int, db: Session = Depends(get_db)):
    logger.info(f"Deleting video {video_id}")
    
    # Load video from database
    video: Video | None = db.query(Video).filter(Video.id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    # Delete the encrypted file from disk
    if os.path.exists(video.storage_path):
        try:
            os.remove(video.storage_path)
            logger.info(f"Deleted file: {video.storage_path}")
        except Exception as e:
            logger.error(f"Error deleting file {video.storage_path}: {e}")
            # Continue with DB deletion even if file deletion fails
    
    # Delete from database
    try:
        db.delete(video)
        db.commit()
        logger.info(f"Deleted video {video_id} from database")
        return {"message": "Video deleted successfully", "id": video_id}
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting video from database: {e}")
        raise HTTPException(status_code=500, detail=f"Error deleting video: {str(e)}")


@app.get("/api/health")
def health():
    return JSONResponse({"status": "ok"})


