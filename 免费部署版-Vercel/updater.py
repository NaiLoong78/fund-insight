from pathlib import Path
from config_store import ConfigStore
from data_service import FundDataService


BASE = Path(__file__).resolve().parent
config = ConfigStore(BASE / "data" / "config.json").load()
service = FundDataService(BASE / "data")


def progress(i, total, msg):
    print(f"[{i}/{total}] {msg}", flush=True)


if __name__ == "__main__":
    funds = service.update(progress, int(config.get("candidate_limit", 80)))
    print(f"更新完成：{len(funds)} 只，Top20 已生成。")

