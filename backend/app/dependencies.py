from fastapi import Header, HTTPException, Depends
from firebase_admin import auth

from app.database.firestore import db, init_firebase


def verify_firebase_token(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization.removeprefix("Bearer ").strip()
    try:
        init_firebase()
        return auth.verify_id_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired authentication token")


def get_current_user(authorization: str = Header(default="")):
    claims = verify_firebase_token(authorization)
    uid = claims["uid"]
    record = db.collection("users").document(uid).get()
    role = record.to_dict().get("role", "customer") if record.exists else "customer"
    return {"uid": uid, "email": claims.get("email", ""), "name": claims.get("name", ""), "role": role}


def require_customer(user=Depends(get_current_user)):
    if user["role"] != "customer":
        raise HTTPException(status_code=403, detail="Customer access required")
    return user


def require_staff(user=Depends(get_current_user)):
    if user["role"] not in ("support_agent", "admin"):
        raise HTTPException(status_code=403, detail="Staff access required")
    return user


def require_admin(user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user
