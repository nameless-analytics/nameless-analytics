# ------------------------------------------------------------------------------------------------------------------------------------------------------
# NAMELESS ANALYTICS | Firestore sessions migration
# This script copies the sessions array of every user document to the sessions collection (users/{client_id}/sessions/{session_id}).
# Nothing is deleted or overwritten, so the script can be run more than once.
# ------------------------------------------------------------------------------------------------------------------------------------------------------

from concurrent.futures import ThreadPoolExecutor

from google.cloud import firestore


# --------------------------------------------------------------------------------------------------------------
# CONFIGURATION
# --------------------------------------------------------------------------------------------------------------

# Path to your Google Cloud Service Account JSON key
credentials_path = './service_account.json' # Change this

# Users migrated in parallel
max_workers = 20


# --------------------------------------------------------------------------------------------------------------


# Migrate one user in a transaction: concurrent writes from the Server-side Client Tag make it retry, never lose data
@firestore.transactional
def migrate_user(transaction, user_ref):
    user_data = user_ref.get(transaction=transaction).to_dict() or {}
    sessions = [s for s in user_data.get('sessions') or [] if isinstance(s, dict) and s.get('session_id')]

    # User documents created after the sessions collection have no sessions array
    if not sessions:
        return 0

    session_refs = {s['session_id']: user_ref.collection('sessions').document(s['session_id']) for s in sessions}
    existing_sessions = {snapshot.id for snapshot in transaction.get_all(list(session_refs.values())) if snapshot.exists}

    # Copy only missing sessions: a session document already written by the Server-side Client Tag is newer than the array
    copied_sessions = 0

    for session in sessions:
        if session['session_id'] in existing_sessions:
            continue

        transaction.create(session_refs[session['session_id']], session)
        existing_sessions.add(session['session_id'])
        copied_sessions += 1

    # Keep the highest sessions count: the Server-side Client Tag may have already counted new sessions
    session_count = user_data.get('user_session_count')
    session_numbers = [s['session_number'] for s in sessions if is_number(s.get('session_number'))]
    new_session_count = int(max([session_count if is_number(session_count) else 0] + session_numbers))

    if new_session_count != session_count:
        transaction.update(user_ref, {'user_session_count': new_session_count})

    return copied_sessions


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def migrate_sessions():

    print("👉 Copy sessions from user documents to the sessions collection")

    try:
        db = firestore.Client.from_service_account_json(credentials_path)
        user_refs = list(db.collection('users').list_documents())
    except Exception as e:
        print(f"  🔴 Firestore Error: {e}")
        print("Function execution end: 👎")
        return

    def run(user_ref):
        try:
            return migrate_user(db.transaction(), user_ref), None
        except Exception as e:
            return 0, e

    migrated_users = 0
    copied_sessions = 0
    failed_users = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for checked_users, (user_ref, (copied, error)) in enumerate(zip(user_refs, executor.map(run, user_refs)), start=1):
            if error:
                failed_users += 1
                print(f"  🔴 Firestore Error on user '{user_ref.id}': {error}")
            elif copied > 0:
                migrated_users += 1
                copied_sessions += copied

            if checked_users % 1000 == 0:
                print(f"  👉 {checked_users} of {len(user_refs)} users checked")

    print(f"  🟢 Firestore: {len(user_refs)} users checked, {copied_sessions} sessions copied for {migrated_users} users")

    if failed_users > 0:
        print(f"  🔴 Firestore: {failed_users} users not migrated. Run the script again.")
        print("Function execution end: 👎")
        return

    print("Function execution end: 👍")


# --------------------------------------------------------------------------------------------------------------


if __name__ == "__main__":
    print("NAMELESS ANALYTICS")
    print("FIRESTORE SESSIONS MIGRATION")

    migrate_sessions()
