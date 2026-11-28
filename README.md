# 剧场舞台吊杆检修排窗

根据排练隔离时段形成检修单，空载确认缺失时停留在待复核。 工作台面向剧院机械主管，处理吊杆点检单和划定无排练检修窗。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18211`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

```sh
docker compose exec -T app python -m flybarservice.cli evidence
docker compose exec -T app python -m flybarservice.cli compare --capacity 0
docker compose down
```

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
