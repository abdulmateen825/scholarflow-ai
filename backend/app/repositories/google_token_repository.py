from app.db.database import connection


class GoogleTokenRepository:
    def get(self):
        with connection() as db:
            row = db.execute("SELECT * FROM google_tokens WHERE id=1").fetchone()
        return dict(row) if row else None

    def save(self, token: dict):
        with connection() as db:
            db.execute("""INSERT INTO google_tokens(id,access_token,refresh_token,token_uri,client_id,scopes,expires_at,profile_name)
            VALUES(1,:access_token,:refresh_token,:token_uri,:client_id,:scopes,:expires_at,:profile_name)
            ON CONFLICT(id) DO UPDATE SET access_token=excluded.access_token,refresh_token=excluded.refresh_token,
            token_uri=excluded.token_uri,client_id=excluded.client_id,scopes=excluded.scopes,expires_at=excluded.expires_at,
            profile_name=excluded.profile_name""", {**token, "profile_name": token.get("profile_name", "")})

    def update_profile_name(self, profile_name: str):
        with connection() as db:
            db.execute("UPDATE google_tokens SET profile_name=? WHERE id=1", (profile_name.strip(),))

    def delete(self):
        with connection() as db:
            db.execute("DELETE FROM google_tokens WHERE id=1")

    def update_access(self, access_token: str, expires_at: str, refresh_token: str | None = None):
        with connection() as db:
            db.execute("UPDATE google_tokens SET access_token=?,expires_at=?,refresh_token=COALESCE(?,refresh_token) WHERE id=1", (access_token, expires_at, refresh_token))


google_token_repository = GoogleTokenRepository()
