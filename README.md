# AI 渠道雷达（AI Channel Radar）

永久在线的 AI 会员订阅比价与风控排雷工作台，每小时通过 GitHub Actions 自动同步公开卡网报价并执行文字游戏排雷规则。

## 本地运行与更新数据

```bash
python3 scripts/sync.py
python3 -m http.server 4173 --directory public
```

随后访问 `http://127.0.0.1:4173/`。
