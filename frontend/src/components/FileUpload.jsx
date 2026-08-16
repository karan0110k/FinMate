import { useRef, useState } from "react";
import { uploadStatement } from "../api/client";

export default function FileUpload({ onImported }) {
  const inputRef = useRef(null);
  const [status, setStatus] = useState("idle"); // idle | uploading | done | error
  const [message, setMessage] = useState("");

  const handleFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setStatus("uploading");
    setMessage("");

    try {
      const result = await uploadStatement(file);
      setStatus("done");
      setMessage(
        `🎉 Successfully imported ${result.added} transaction${result.added === 1 ? "" : "s"}.`
      );
      onImported();
    } catch (err) {
      setStatus("error");
      setMessage(err.response?.data?.error || "Import failed");
    } finally {
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  return (
    <div className="card upload-card">
      <h2>📂 Import Statement</h2>
      <p className="muted">
        Upload a CSV or PDF statement — AI parses transactions and auto-categorizes them in bulk.
      </p>
      <label className="upload-dropzone">
        <input
          ref={inputRef}
          type="file"
          accept=".csv,.pdf"
          onChange={handleFile}
          hidden
        />
        <span className="upload-icon">📄</span>
        {status === "uploading" ? "⚡ Reading statement..." : "Drop or click to choose a .CSV or .PDF statement"}
      </label>
      {message && (
        <p className={status === "error" ? "error" : "muted"} style={{ marginTop: "12px" }}>
          {message}
        </p>
      )}
    </div>
  );
}
