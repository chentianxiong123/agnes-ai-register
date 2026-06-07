# Agnes AI 批量注册机

自动注册 Agnes AI 平台账号的工具，支持批量并发注册，自动获取临时邮箱、接收验证码、创建 API Key。

## 功能

- 自动创建临时邮箱（使用 [Mail.tm](https://mail.tm) 免费服务）
- 自动接收注册验证码
- 自动注册 Agnes AI 账号
- 自动登录获取 Token
- 自动创建 API Key
- 支持多线程并发
- 自动保存账号信息到 `accounts.json` 和 `keys.txt`

## 快速开始

### 1. 安装依赖

```bash
pip install requests
```

### 2. 运行脚本

```bash
python "register copy.py"
```

### 3. 自定义配置

修改脚本顶部的参数：

```python
REGISTER_COUNT = 10   # 注册数量
THREAD_COUNT = 1      # 并发数 (建议 1-3)
TOKEN_NAME = "auto"   # API Key 名称
```

## 输出文件

- `accounts.json` - 完整账号信息（邮箱、密码、Token、Key）
- `keys.txt` - 仅 API Keys 列表

## API 端点

| 端点 | 用途 |
|------|------|
| `https://api.mail.tm` | 临时邮箱服务 |
| `https://platform-backend.agnes-ai.com/api/verification` | 发送验证码 |
| `https://platform-backend.agnes-ai.com/api/user/register` | 注册账号 |
| `https://platform-backend.agnes-ai.com/api/user/login` | 登录 |
| `https://platform-backend.agnes-ai.com/api/token` | 创建 API Key |

## 注意事项

- Mail.tm 偶发限流（429），脚本会自动跳过
- 单线程约 1 个/分钟，多线程可加速但触发限流
- 临时邮箱域名：`wshu.net`

## License

仅供学习使用。
