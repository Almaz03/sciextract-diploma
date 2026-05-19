import { useState, useRef } from "react";
import { UploadCloud, X } from "lucide-react";
import { useLocale } from "../../hooks/useLocale";

interface UploadZoneProps {
  file: File | null;
  onFileSelect: (file: File | null) => void;
}

export function UploadZone({ file, onFileSelect }: UploadZoneProps) {
  const { t } = useLocale();
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFiles = (files: FileList | null) => {
    if (files?.[0]) onFileSelect(files[0]);
  };

  if (file) {
    return (
      <div className="file-card">
        <div className="file-pdf-icon">PDF</div>
        <div className="file-meta">
          <div className="file-name">{file.name}</div>
          <div className="file-size">{(file.size / 1024 / 1024).toFixed(1)} MB · PDF</div>
        </div>
        <button className="file-x focus-ring" onClick={() => onFileSelect(null)} aria-label={t("upload.remove")}>
          <X size={16} />
        </button>
      </div>
    );
  }

  return (
    <div
      className={`upload ${drag ? "drag" : ""}`}
      onClick={() => inputRef.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); handleFiles(e.dataTransfer.files); }}
    >
      <UploadCloud size={40} strokeWidth={1.5} className="cloud" />
      <div className="upload-primary">{t("upload.dropText")}</div>
      <div className="upload-hint">{t("upload.hint")}</div>
      <input
        ref={inputRef}
        type="file"
        accept=".pdf"
        style={{ display: "none" }}
        onChange={(e) => handleFiles(e.target.files)}
      />
    </div>
  );
}
