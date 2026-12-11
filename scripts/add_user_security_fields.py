
from app.database.db import get_connection


def migrate():
    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        }

        if not columns:
            raise RuntimeError("Users table does not exist.")

        if "must_change_password" not in columns:
            conn.execute("""
                ALTER TABLE users
                ADD COLUMN must_change_password
                INTEGER NOT NULL DEFAULT 0
                CHECK (must_change_password IN (0, 1))
            """)

            print("Added must_change_password column.")
        else:
            print("must_change_password already exists.")

        if "session_version" not in columns:
            conn.execute("""
                ALTER TABLE users
                ADD COLUMN session_version
                INTEGER NOT NULL DEFAULT 0
                CHECK (session_version >= 0)
            """)

            print("Added session_version column.")
        else:
            print("session_version already exists.")

        conn.commit()

        print("User security migration completed successfully.")

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
