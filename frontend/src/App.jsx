import React, { useEffect, useState } from 'react'

export default function App() {
  const [file, setFile] = useState(null)
  const [videos, setVideos] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [deletingId, setDeletingId] = useState(null)

  const fetchVideos = async () => {
    try {
      const res = await fetch('/api/videos')
      const data = await res.json()
      setVideos(data)
    } catch (err) {
      setError('Failed to load videos')
    }
  }

  useEffect(() => {
    fetchVideos()
  }, [])

  const onUpload = async (e) => {
    e.preventDefault()
    if (!file) return
    setUploading(true)
    setError(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await fetch('/api/upload', { method: 'POST', body: fd })
      if (res.ok) {
        setFile(null)
        // Reset file input
        e.target.reset()
        await fetchVideos()
        alert('Upload successful!')
      } else {
        const errorData = await res.json().catch(() => ({ detail: 'Upload failed' }))
        setError(errorData.detail || 'Upload failed')
      }
    } catch (err) {
      setError('Upload failed: ' + err.message)
    } finally {
      setUploading(false)
    }
  }

  const handlePlay = (id) => {
    setSelectedId(id)
    setLoading(true)
    setError(null)
  }

  const handleVideoLoad = () => {
    setLoading(false)
  }

  const handleVideoError = (e) => {
    setLoading(false)
    setError('Failed to load video. Please try again.')
    console.error('Video error:', e)
  }

  const handleDelete = async (id, e) => {
    e.stopPropagation() // Prevent triggering play if clicked
    if (!window.confirm('Are you sure you want to delete this video?')) {
      return
    }
    
    setDeletingId(id)
    setError(null)
    try {
      const res = await fetch(`/api/videos/${id}`, { method: 'DELETE' })
      if (res.ok) {
        // If the deleted video was playing, clear the player
        if (selectedId === id) {
          setSelectedId(null)
        }
        // Refresh the video list
        await fetchVideos()
      } else {
        const errorData = await res.json().catch(() => ({ detail: 'Delete failed' }))
        setError(errorData.detail || 'Delete failed')
      }
    } catch (err) {
      setError('Delete failed: ' + err.message)
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div style={{ maxWidth: 900, margin: '2rem auto', fontFamily: 'sans-serif', padding: '0 1rem' }}>
      <h2>Secure Video Upload + Kafka Playback</h2>
      
      {error && (
        <div style={{ 
          padding: '0.75rem', 
          backgroundColor: '#fee', 
          color: '#c33', 
          borderRadius: '4px', 
          marginBottom: '1rem' 
        }}>
          {error}
        </div>
      )}

      <div style={{ marginBottom: '2rem', padding: '1rem', backgroundColor: '#f5f5f5', borderRadius: '4px' }}>
        <h3 style={{ marginTop: 0 }}>Upload Video</h3>
        <form onSubmit={onUpload}>
          <input 
            type="file" 
            accept="video/*" 
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            disabled={uploading}
            style={{ marginBottom: '0.5rem', display: 'block' }}
          />
          <button 
            type="submit" 
            disabled={!file || uploading}
            style={{ 
              padding: '0.5rem 1rem', 
              backgroundColor: uploading ? '#ccc' : '#007bff', 
              color: 'white', 
              border: 'none', 
              borderRadius: '4px',
              cursor: uploading ? 'not-allowed' : 'pointer'
            }}
          >
            {uploading ? 'Uploading...' : 'Upload'}
          </button>
        </form>
      </div>

      <div style={{ marginBottom: '2rem' }}>
        <h3>Uploaded Videos</h3>
        {videos.length === 0 ? (
          <p style={{ color: '#666' }}>No videos uploaded yet.</p>
        ) : (
          <ul style={{ listStyle: 'none', padding: 0 }}>
            {videos.map(v => (
              <li 
                key={v.id} 
                style={{ 
                  padding: '0.75rem', 
                  marginBottom: '0.5rem', 
                  backgroundColor: selectedId === v.id ? '#e3f2fd' : '#f9f9f9',
                  borderRadius: '4px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between'
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', flex: 1 }}>
                  <button 
                    onClick={() => handlePlay(v.id)} 
                    style={{ 
                      marginRight: '1rem', 
                      padding: '0.5rem 1rem',
                      backgroundColor: '#28a745',
                      color: 'white',
                      border: 'none',
                      borderRadius: '4px',
                      cursor: 'pointer'
                    }}
                  >
                    ▶ Play
                  </button>
                  <span style={{ flex: 1 }}>{v.filename}</span>
                </div>
                <button 
                  onClick={(e) => handleDelete(v.id, e)}
                  disabled={deletingId === v.id}
                  style={{ 
                    padding: '0.5rem 1rem',
                    backgroundColor: deletingId === v.id ? '#ccc' : '#dc3545',
                    color: 'white',
                    border: 'none',
                    borderRadius: '4px',
                    cursor: deletingId === v.id ? 'not-allowed' : 'pointer',
                    marginLeft: '1rem'
                  }}
                >
                  {deletingId === v.id ? 'Deleting...' : '🗑️ Delete'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {selectedId && (
        <div style={{ marginTop: '2rem' }}>
          <h3>Video Player</h3>
          {loading && (
            <div style={{ 
              padding: '2rem', 
              textAlign: 'center', 
              backgroundColor: '#f5f5f5', 
              borderRadius: '4px',
              marginBottom: '1rem'
            }}>
              Loading video from Kafka stream...
            </div>
          )}
          <video
            key={selectedId}
            controls
            width="100%"
            style={{ maxWidth: '800px', backgroundColor: '#000' }}
            src={`/api/stream/${selectedId}`}
            onLoadedData={handleVideoLoad}
            onError={handleVideoError}
            onLoadStart={() => setLoading(true)}
          >
            Your browser does not support the video tag.
          </video>
          <p style={{ color: '#666', fontSize: '0.9rem', marginTop: '0.5rem' }}>
            Video is decrypted and streamed via Apache Kafka
          </p>
        </div>
      )}
    </div>
  )
}


