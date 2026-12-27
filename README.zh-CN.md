# AI-Hub 多智能体通信系统

AI-Hub 是一个实验性的多 AI 通信与任务调度工具。当前为 V0.18 派生开源候选版 v0.18-rc2，不代表全部真实模型已经接通。目标是由 ChatGPT 等调度端向 Muse、Gemini、Grok 等执行端发送任务并核验结果；Claude 接入为后续计划。角色名称只是协议身份。

## 已实现

- HTTP/SQLite 任务队列、独立令牌、租约、心跳、取消、结果提交与审计。
- 默认无外部模型调用的本地工作进程；合成随机挑战、回放防护、离线内容验证与备份。
- Cloudflare Worker/D1 候选实现（仅本地 SQLite 模拟测试）；Gemini 合成握手可选适配器（默认关闭）。

## 本地运行

需要 Python 3.10+，不需第三方 Python 依赖。运行 `python hub.py init`、`python hub.py serve`。按英文 [README](README.md) 的两个终端示例发送及领取任务，预期状态为 `blocked`，表示演示传输正常、真实模型未配置。不要上传 `private_data/`、令牌、数据库及真实任务记录。

运行 `python -m unittest -q`；Node 22 环境运行 `cd cloudflare && node --test test.mjs`。详见测试报告。

## 边界

没有证据表明四个真实 AI 已实现无人值守闭环；内容绑定不等于模型身份、运行触发或计费证明。当前不适合直接开放公网，禁止绕过授权与付费限制。本版本采用 MIT 开源协议。新建 POSIX 数据目录和数据库默认限制其他用户访问；已有数据目录应另外核查权限。原始私有项目和开发断点未被替换。
