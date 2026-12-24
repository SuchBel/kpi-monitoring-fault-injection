import pytest

from kpibench import config, data


def test_missing_dataset_stops_with_instructions(tmp_path):
    with pytest.raises(data.DatasetError, match="kaggle.com"):
        data.load_sales(tmp_path)


def test_unexpected_columns_are_rejected(tmp_path):
    (tmp_path / "store.csv").write_text("Store,Something\n1,2\n")
    with pytest.raises(data.DatasetError, match="unexpected columns"):
        data.load_stores(tmp_path)


@pytest.mark.integration
def test_real_files_have_the_documented_shape():
    if not (config.RAW_DIR / "train.csv").exists():
        pytest.skip("dataset not downloaded")
    sales, stores = data.load_sales(), data.load_stores()
    assert (len(sales), len(stores)) == (1_017_209, 1115)
    assert not sales.duplicated(["Store", "Date"]).any()
