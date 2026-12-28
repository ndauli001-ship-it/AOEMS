"use client";
import { useState } from "react";

export function Avatar({ id, name, size = 40 }: { id: number; name: string; size?: number }) {
  const [failed, setFailed] = useState(false);
  const style = { width: size, height: size, flex: "none" };
  return failed
    ? <span className="avatar" style={style}>{name[0]}</span>
    : <img className="avatar" style={{ ...style, objectFit: "cover" }} src={`/api/users/${id}/photo`} alt={`Picture of ${name}`} onError={() => setFailed(true)} />;
}

// Phone photos are large, so they are cropped square and shrunk in the browser before upload.
export function PhotoUpload() {
  const [error, setError] = useState("");
  async function save(f: File) {
    const image = await createImageBitmap(f);
    const side = Math.min(image.width, image.height), canvas = document.createElement("canvas");
    canvas.width = canvas.height = 320;
    canvas.getContext("2d")!.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, 320, 320);
    const body = new FormData();
    body.append("file", await new Promise<Blob>(done => canvas.toBlob(b => done(b!), "image/jpeg", 0.85)), "me.jpg");
    const r = await fetch("/api/me/photo", { method: "POST", body });
    if (!r.ok) throw new Error("The picture was not saved");
    location.reload();
  }
  return <>
    <label>Change profile picture<input type="file" accept="image/png,image/jpeg" onChange={e => { const f = e.target.files?.[0]; if (f) save(f).catch(() => setError("Choose a PNG or JPG picture")); }} /></label>
    <button className="ghost" onClick={() => fetch("/api/me/photo", { method: "DELETE" }).then(() => location.reload())}>Remove picture</button>
    {error && <p role="alert">{error}</p>}
  </>;
}
