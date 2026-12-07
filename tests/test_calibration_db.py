from backend import supabase_db


class _Result:
    def __init__(self, data):
        self.data = data


class _Query:
    def __init__(self, client, table):
        self.client = client
        self.table_name = table
        self.filters = {}
        self.selected = None

    def select(self, columns):
        self.selected = columns
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def in_(self, column, values):
        self.filters[column] = set(values)
        return self

    def order(self, _column):
        return self

    def limit(self, _value):
        return self

    def execute(self):
        self.client.calls.append((self.table_name, dict(self.filters)))
        if self.table_name == "judge_calibration_items":
            data = [
                dict(row)
                for row in self.client.items
                if row.get("dataset_id") == self.filters.get("dataset_id")
            ]
            if "split" in self.filters:
                data = [row for row in data if row.get("split") == self.filters["split"]]
        elif self.table_name == "judge_calibration_reviews":
            item_ids = self.filters.get("item_id", set())
            data = [row for row in self.client.reviews if row["item_id"] in item_ids]
        elif self.table_name == "judge_calibration_adjudications":
            item_ids = self.filters.get("item_id", set())
            data = [row for row in self.client.adjudications if row["item_id"] in item_ids]
        else:
            raise AssertionError(f"Unexpected table: {self.table_name}")
        return _Result(data)


class _Client:
    def __init__(self):
        self.calls = []
        self.items = [
            {"item_id": "item-a", "dataset_id": "dataset-1", "split": "validation"},
            {"item_id": "item-b", "dataset_id": "dataset-1", "split": "validation"},
            {"item_id": "item-c", "dataset_id": "dataset-1", "split": "holdout"},
        ]
        self.reviews = [
            {"item_id": "item-a", "review_id": "review-a1"},
            {"item_id": "item-a", "review_id": "review-a2"},
            {"item_id": "item-b", "review_id": "review-b1"},
        ]
        self.adjudications = [{"item_id": "item-b"}]

    def table(self, name):
        return _Query(self, name)


def test_list_calibration_items_batches_review_and_adjudication_lookups(monkeypatch):
    client = _Client()
    monkeypatch.setattr(supabase_db, "get_client", lambda: client)

    rows = supabase_db.list_calibration_items("dataset-1")

    assert [row["item_id"] for row in rows] == ["item-a", "item-b", "item-c"]
    assert [row["review_count"] for row in rows] == [2, 1, 0]
    assert [row["adjudicated"] for row in rows] == [False, True, False]

    # One item query plus one batched query per review-state table, independent
    # of the number of items returned.
    assert [call[0] for call in client.calls] == [
        "judge_calibration_items",
        "judge_calibration_reviews",
        "judge_calibration_adjudications",
    ]
    assert client.calls[1][1]["item_id"] == {"item-a", "item-b", "item-c"}
    assert client.calls[2][1]["item_id"] == {"item-a", "item-b", "item-c"}


def test_list_calibration_items_returns_early_for_empty_dataset(monkeypatch):
    client = _Client()
    client.items = []
    monkeypatch.setattr(supabase_db, "get_client", lambda: client)

    assert supabase_db.list_calibration_items("missing-dataset") == []
    assert len(client.calls) == 1
