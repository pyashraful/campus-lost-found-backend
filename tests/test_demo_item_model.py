from sqlalchemy import DateTime

from app.models import DemoItem


def test_demo_item_model_matches_reference_shape() -> None:
    table = DemoItem.__table__

    assert table.name == "demo_items"
    assert [column.name for column in table.columns] == [
        "id",
        "name",
        "description",
        "is_active",
        "created_at",
    ]
    assert table.c.name.nullable is False
    assert table.c.description.nullable is True
    assert table.c.is_active.nullable is False
    assert table.c.created_at.nullable is False
    assert isinstance(table.c.created_at.type, DateTime)
    assert table.c.created_at.type.timezone is True
