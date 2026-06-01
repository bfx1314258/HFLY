# X 美股推荐价格追踪

这是一个自包含的 Python Web 工具，用于分析 X 用户近期推文中的美股 ticker，并对比推文日期附近的价格与当前价格。

## 功能

- 手动输入 X 用户主页地址或 `@用户名`。
- 通过 X API 拉取用户资料和近期公开推文。
- 识别 cashtag（例如 `$NVDA`）和少量常见公司名称。
- 使用 Yahoo Finance chart 接口查询推荐日期附近的收盘价和当前价格。
- 展示涨跌金额、涨跌幅、推文内容和用户信息。
- 未配置 X API Token 时，可用示例数据验证完整页面流程。

## 运行

实时拉取 X 数据需要配置 Bearer Token：

`export X_BEARER_TOKEN="你的 X API Bearer Token"`

启动本地服务：

`python -m x_stock_tracker.server --host 127.0.0.1 --port 8000`

打开：

`http://127.0.0.1:8000`

## 说明

推荐时价格使用推荐日期当天或之后最近一个交易日的日收盘价，因此不是逐笔成交价。X 推文是否属于“推荐”由关键词（如 bullish、buy、看多、买入）做轻量判断；没有关键词时会标记为“仅提及”。
