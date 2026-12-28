from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from .db import *
from .deps import admin, db, log, ready
from .social import contacts_of

router = APIRouter(prefix="/api")

def kind(data):
    return "image/png" if data.startswith(b"\x89PNG") else "image/jpeg" if data.startswith(b"\xff\xd8\xff") else None

@router.post("/me/photo")
def upload(file: UploadFile, u=Depends(ready), s=Depends(db)):
    data = file.file.read(300_001)
    if not kind(data) or len(data) > 300_000:
        raise HTTPException(422, "Upload a PNG or JPG picture")
    s.merge(Photo(user_id=u.id, data=data)); log(s, u.id, "photo_changed", f"user:{u.id}"); s.commit()
    return {}

def remove(s, actor, uid):
    p = s.get(Photo, uid)
    if p:
        s.delete(p); log(s, actor, "photo_removed", f"user:{uid}"); s.commit()
    return {}

@router.delete("/me/photo")
def remove_own(u=Depends(ready), s=Depends(db)):
    return remove(s, u.id, u.id)

@router.delete("/users/{uid}/photo")
def remove_any(uid: int, a=Depends(admin), s=Depends(db)):
    return remove(s, a.id, uid)

@router.get("/users/{uid}/photo")
def photo(uid: int, u=Depends(ready), s=Depends(db)):
    if uid != u.id and u.role != "admin" and uid not in [x.id for x in contacts_of(s, u)]:
        raise HTTPException(403, "Not allowed")
    p = s.get(Photo, uid)
    if not p:
        raise HTTPException(404, "No picture")
    return Response(p.data, media_type=kind(p.data), headers={"Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff"})
