# DataPilot AI — C端 AI 数据分析智能体 MVP

一个可本地运行的 Web 应用：上传 CSV / Excel，查看数据质量和预览，并通过自然语言向大模型提问。模型通过 function/tool calling 调用受控的 Pandas 分析工具，返回基于真实计算的结果。

## 功能

- CSV、XLSX、XLS 上传（最大 20 MB）
- 数据概览：行列数、字段类型、缺失值、重复行、数据预览
- 自然语言问答：通过模型 API 理解问题
- 受控分析工具：数据概况、数值描述统计、分组聚合、相关性、筛选、类别频次
- 可选图表：模型返回基于工具结果的 JSON 图表描述，由前端 Chart.js 渲染
- 展示工具执行记录，方便核对 AI 的计算依据
- 未配置 API Key 时明确提示，不会伪装成真实 AI 分析

## 技术架构

- 前端：HTML / CSS / 原生 JavaScript / Chart.js
- 后端：FastAPI
- 数据分析：Pandas / NumPy
- 模型：OpenAI Python SDK + Chat Completions tool calling
- 数据暂存在后端内存，服务重启后清空；这是 MVP，不适合多用户生产部署。

```text
.
├── app.py                       # 兼容入口：uvicorn app:app
├── backend/app/
│   ├── api/routes/              # 数据集、AI 分析、区域监控 API
│   ├── core/config.py           # 服务端环境配置
│   ├── services/                # 文件、分析工具、模型和监控业务
│   └── main.py                  # FastAPI 应用组合与静态资源挂载
├── static/index.html            # 单页前端
├── tests/                       # API 与分析工具测试
├── .env.example                 # 配置模板，不含真实凭证
└── requirements.txt
```

## 启动步骤

需要 Python 3.10 或更高版本。

### 1. 解压并进入项目目录

```bash
cd datapilot-ai
```

### 2. 创建虚拟环境

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows PowerShell：

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 配置 API Key

```bash
cp .env.example .env
```

编辑 `.env`，把 `OPENAI_API_KEY=your_api_key_here` 替换为你实际可用的 API Key。不要把 `.env` 上传到 GitHub，也不要把 Key 写进前端代码。

如果使用兼容 OpenAI API 的服务，可按服务商说明设置 `OPENAI_BASE_URL` 和 `OPENAI_MODEL`。不同服务商对工具调用参数的支持可能不同。

### 5. 启动

```bash
uvicorn backend.app.main:app --reload
```

也可以使用兼容入口 `uvicorn app:app --reload`。

浏览器打开：

- Web 应用：http://127.0.0.1:8000
- API 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/api/health

请通过 FastAPI 地址访问网页，不要直接双击 `static/index.html`，否则浏览器请求可能无法连接后端。

## 推荐测试问题

上传一份包含类别列和数值列的数据，例如订单数据中有 `channel`、`sales`、`orders` 等字段，然后提问：

- `请检查数据质量，包括缺失值、重复行和字段类型。`
- `按 channel 分组，计算 sales 的总和。`
- `请计算 sales 的平均值、中位数、最大值和最小值。`
- `筛选 sales 大于 1000 的记录。`
- `请分析 orders 和 sales 的相关性。`

字段名必须与文件中的列名一致。数据分析工具不会执行模型生成的任意 Python 代码或 SQL。

## 数据安全和已知限制

- 当前上传文件保存在服务进程内存，不写入磁盘；但数据会被发送到配置的模型 API 的提示上下文中（当前实现会传入数据概况和前 8 行预览），请勿上传敏感、个人身份或受监管数据。
- API Key 仅应放在后端 `.env` 文件中。
- 当前未实现登录、多租户、持久化、任务队列、限流、审计日志和生产级沙箱。
- 仅提供 allowlist 工具，避免执行任意模型生成代码；复杂统计、时间序列、机器学习等可在后续阶段扩展。
- 图表生成依赖模型返回严格 JSON。若模型没有正确输出图表描述，文字分析仍可能正常显示。
- 生产部署前需要增加鉴权、上传内容检查、数据生命周期管理、限流和错误日志。

## 区域经营监控

监控页支持上传 CSV / Excel，文件必须包含以下字段：

`date`、`country`、`channel`、`first_orders`、`orders_2_in_7d`、`orders_3_in_7d`、`orders_3_in_15d`

也可在后端 `.env` 中配置 `MONITOR_DATABASE_URL` 和 `MONITOR_SQL_QUERY`，再从页面点击“连接已配置的数据集”。查询由服务端执行，只允许单条只读 `SELECT` / `WITH` 查询；数据库账号应使用只读权限。建议不要把生产数据库凭据放进 `.env` 以外的位置。

## 测试

安装依赖后运行：

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

## 分阶段开发路线

1. **阶段 1（本仓库）**：可运行 MVP、上传文件、数据预览、基础分析工具、模型 tool calling。
2. 阶段 2：更好的图表 JSON 协议、可视化分析计划、字段语义识别、报告导出。
3. 阶段 3：数据库持久化、用户登录、项目/会话管理、任务历史。
4. 阶段 4：安全加固、测试、Docker 部署、观测与评估。
