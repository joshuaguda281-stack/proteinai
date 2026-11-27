import { useId, useRef, useState } from 'react'
import { Camera, CheckCircle2, ImagePlus, UploadCloud, X } from 'lucide-react'

function formatSize(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

// Drag-and-drop area. The "Choose" and "Camera" buttons make it fully usable by keyboard,
// phone and screen reader: drag and drop is an extra, never the only way.
export default function ImageDropzone({ file, preview, onFile, onClear, disabled }) {
  const uid = useId()
  const fileInput = useRef(null)
  const cameraInput = useRef(null)
  const [dragging, setDragging] = useState(false)

  function handleDrop(event) {
    event.preventDefault()
    setDragging(false)
    if (!disabled) onFile(event.dataTransfer.files?.[0])
  }

  function handleChange(event) {
    onFile(event.target.files?.[0])
    event.target.value = '' // allows choosing the same file again after removing it
  }

  return (
    <div className="dropzone-wrap">
      <div
        className={`dropzone ${dragging ? 'dragging' : ''} ${preview ? 'has-preview' : ''}`}
        onDragOver={event => {
          event.preventDefault()
          if (!disabled) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        {preview ? (
          <img src={preview} alt="Preview of the sample photograph you selected" />
        ) : (
          <div className="dropzone-empty">
            <span className="dropzone-icon" aria-hidden="true">
              <UploadCloud size={30} />
            </span>
            <p className="dropzone-title">Drag a photo here</p>
            <p className="hint">JPEG, PNG, WebP or GIF, up to 8 MB. A clear, well-lit close-up works best.</p>
          </div>
        )}
      </div>

      <div className="dropzone-actions">
        <button type="button" className="btn btn-secondary" onClick={() => fileInput.current?.click()} disabled={disabled}>
          <ImagePlus size={17} aria-hidden="true" />
          {file ? 'Choose a different photo' : 'Choose photo'}
        </button>
        <button type="button" className="btn btn-secondary" onClick={() => cameraInput.current?.click()} disabled={disabled}>
          <Camera size={17} aria-hidden="true" />
          Use camera
        </button>
      </div>

      <input
        id={`${uid}-file`}
        ref={fileInput}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/gif"
        className="visually-hidden"
        tabIndex={-1}
        aria-label="Choose a sample photograph"
        onChange={handleChange}
      />
      <input
        ref={cameraInput}
        type="file"
        accept="image/*"
        capture="environment"
        className="visually-hidden"
        tabIndex={-1}
        aria-label="Take a sample photograph with the camera"
        onChange={handleChange}
      />

      {file && (
        <div className="file-chip" role="status">
          <CheckCircle2 size={16} aria-hidden="true" />
          <span className="file-name">{file.name}</span>
          <span className="file-size">{formatSize(file.size)}</span>
          <button type="button" className="icon-btn" onClick={onClear} disabled={disabled} aria-label={`Remove ${file.name}`}>
            <X size={16} aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  )
}
