from app.models import User


def test_user_model_is_registered_with_metadata() -> None:
    table = User.__table__

    assert table.name == "users"
    assert [column.name for column in table.columns] == [
        "id",
        "name",
        "email",
        "created_at",
    ]
    assert table.c.name.nullable is False
    assert table.c.email.nullable is False
    assert table.c.email.unique is True
