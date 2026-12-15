from src.services.auth_service import authenticate_user, register_user


def test_register_and_login_roles(db_session):
    ok, _, edu = register_user(db_session, "Prof Jane", "jane@uni.edu", "Secret123", "educator")
    assert ok and edu.role == "educator"

    ok2, _, stu = register_user(db_session, "Bob Lee", "bob@uni.edu", "Secret123", "student")
    assert ok2 and stu.role == "student"

    ok_dup, msg, _ = register_user(db_session, "Dup", "jane@uni.edu", "Secret123", "educator")
    assert not ok_dup and "already exists" in msg

    ok_auth, _, logged = authenticate_user(db_session, "jane@uni.edu", "Secret123")
    assert ok_auth and logged.id == edu.id

    bad_auth, _, _ = authenticate_user(db_session, "jane@uni.edu", "WrongPass")
    assert not bad_auth