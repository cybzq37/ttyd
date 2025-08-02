# TTYD Python客户端

一个功能完整的Python TTYD WebSocket客户端，能够与ttyd服务端进行交互，实现类似SSH终端的效果，支持用户名密码认证。

## 特性

- ✅ **完整的TTYD协议支持** - 支持所有TTYD WebSocket消息类型
- ✅ **用户认证** - 支持用户名密码基本认证
- ✅ **终端交互** - 完整的终端输入输出处理
- ✅ **特殊按键支持** - 支持Ctrl+C、Ctrl+D、ESC序列等
- ✅ **窗口大小调整** - 自动处理终端窗口大小变化
- ✅ **SSL/TLS支持** - 支持安全连接
- ✅ **自动重连** - 连接断开时自动重连
- ✅ **性能统计** - 提供连接和传输统计信息
- ✅ **库模式** - 可作为库集成到其他项目中

## 安装

### 依赖要求

- Python 3.7+
- Linux/Unix系统（Windows需要额外配置）

### 安装依赖

```bash
pip install -r requirements.txt
```

或者直接安装：

```bash
pip install websockets
```

## 使用方法

### 基本客户端

最简单的使用方式：

```bash
# 连接到本地ttyd服务
python ttyd_client.py ws://localhost:7681

# 使用用户名密码认证
python ttyd_client.py ws://localhost:7681 -u admin -p password

# 不使用认证
python ttyd_client.py ws://localhost:7681 --no-auth
```

### 高级客户端

功能更丰富的客户端：

```bash
# 基本连接
python ttyd_advanced_client.py ws://localhost:7681

# 使用SSL连接
python ttyd_advanced_client.py wss://secure.example.com:8080 -u user -p pass

# 自定义重连设置
python ttyd_advanced_client.py ws://192.168.1.100:7681 --max-reconnect 10 --reconnect-delay 5

# 不验证SSL证书
python ttyd_advanced_client.py wss://self-signed.example.com --no-verify-ssl
```

### 命令行参数

#### 基本客户端 (ttyd_client.py)

```
positional arguments:
  url                   TTYD服务器URL (例如: ws://localhost:7681)

optional arguments:
  -h, --help            显示帮助信息
  -u, --username        用户名
  -p, --password        密码
  --no-auth            不使用认证
```

#### 高级客户端 (ttyd_advanced_client.py)

```
positional arguments:
  url                   TTYD服务器URL

optional arguments:
  -h, --help            显示帮助信息
  -u, --username        用户名
  -p, --password        密码
  --no-auth            不使用认证
  --no-verify-ssl      不验证SSL证书
  --timeout TIMEOUT    连接超时时间（秒）
  --max-reconnect N    最大重连次数
  --reconnect-delay N  重连延迟（秒）
```

## 作为库使用

### 简单示例

```python
import asyncio
from ttyd_lib import create_ttyd_client

async def main():
    def on_output(text):
        print(text, end='')
    
    client = await create_ttyd_client(
        url="ws://localhost:7681",
        username="admin",
        password="password"
    )
    
    client.on_output = on_output
    
    if await client.connect():
        # 发送命令
        await client.send_input("ls -la\n")
        
        # 监听输出
        await client.listen()

asyncio.run(main())
```

### 高级示例

```python
import asyncio
from ttyd_lib import TTYDConfig, TTYDClientLib

async def advanced_example():
    # 配置客户端
    config = TTYDConfig(
        url="ws://localhost:7681",
        username="admin",
        password="password",
        timeout=60,
        verify_ssl=True
    )
    
    client = TTYDClientLib(config)
    
    # 设置回调函数
    client.on_connect = lambda: print("已连接!")
    client.on_disconnect = lambda: print("连接断开!")
    client.on_output = lambda text: print(f"输出: {text}", end='')
    client.on_error = lambda err: print(f"错误: {err}")
    
    try:
        if await client.connect():
            # 发送多个命令
            commands = [
                "whoami\n",
                "pwd\n", 
                "ls -la\n",
                "exit\n"
            ]
            
            for cmd in commands:
                await client.send_input(cmd)
                await asyncio.sleep(1)  # 等待命令执行
            
            # 监听输出
            await client.listen()
            
    finally:
        await client.disconnect()
        
        # 打印统计信息
        stats = client.get_stats()
        print(f"统计信息: {stats}")

asyncio.run(advanced_example())
```

## 配置文件

可以使用配置文件来管理多个服务器连接：

```json
{
    "servers": {
        "local": {
            "url": "ws://localhost:7681",
            "username": "admin",
            "password": "password",
            "verify_ssl": true,
            "timeout": 30
        },
        "remote": {
            "url": "wss://example.com:8080",
            "username": "user",
            "password": "secret",
            "verify_ssl": false,
            "timeout": 60
        }
    },
    "client_settings": {
        "max_reconnect_attempts": 5,
        "reconnect_delay": 2,
        "terminal_encoding": "utf-8",
        "enable_stats": true
    }
}
```

## TTYD服务端设置

### 启动基本的ttyd服务

```bash
# 无认证模式
ttyd bash

# 带认证模式
ttyd -c admin:password bash

# 指定端口
ttyd -p 8080 bash

# SSL模式
ttyd -S -C cert.pem -K key.pem bash
```

### Docker方式运行ttyd

```bash
# 基本运行
docker run -it --rm -p 7681:7681 tsl0922/ttyd

# 带认证
docker run -it --rm -p 7681:7681 tsl0922/ttyd -c admin:password bash
```

## 支持的TTYD协议消息

| 消息类型 | 方向 | 描述 |
|---------|------|------|
| INPUT | 客户端→服务端 | 用户输入数据 |
| OUTPUT | 服务端→客户端 | 终端输出数据 |
| RESIZE | 客户端→服务端 | 终端窗口大小变化 |
| PING | 服务端→客户端 | 心跳检测 |
| PONG | 客户端→服务端 | 心跳响应 |
| SET_WINDOW_TITLE | 服务端→客户端 | 设置窗口标题 |
| SET_PREFERENCES | 服务端→客户端 | 设置终端首选项 |

## 键盘快捷键

在终端会话中，支持以下快捷键：

- `Ctrl+C` - 发送中断信号
- `Ctrl+D` - 发送EOF信号
- `Ctrl+Z` - 发送暂停信号
- `ESC序列` - 方向键、功能键等

## 错误处理

客户端包含完善的错误处理机制：

- **连接失败** - 自动重连（可配置次数和延迟）
- **认证失败** - 显示详细错误信息
- **网络中断** - 自动检测并重连
- **协议错误** - 优雅降级处理

## 性能监控

客户端提供详细的性能统计：

```python
stats = client.get_stats()
print(f"发送消息: {stats['messages_sent']}")
print(f"接收消息: {stats['messages_received']}")
print(f"发送字节: {stats['bytes_sent']}")
print(f"接收字节: {stats['bytes_received']}")
print(f"运行时间: {stats['uptime']}")
```

## 故障排除

### 常见问题

1. **连接被拒绝**
   - 检查ttyd服务是否正在运行
   - 验证URL和端口是否正确
   - 检查防火墙设置

2. **认证失败**
   - 确认用户名和密码正确
   - 检查ttyd服务的认证配置

3. **SSL错误**
   - 使用`--no-verify-ssl`选项跳过证书验证
   - 检查SSL证书是否有效

4. **终端显示异常**
   - 确保终端支持ANSI转义序列
   - 检查终端编码设置

### 调试模式

在代码中添加调试信息：

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## 项目结构

```
.
├── ttyd_client.py          # 基本客户端
├── ttyd_advanced_client.py # 高级客户端
├── ttyd_lib.py            # 客户端库
├── requirements.txt       # 依赖包列表
├── config.json.example    # 配置文件示例
└── README.md              # 说明文档
```

## 许可证

本项目采用MIT许可证。

## 贡献

欢迎提交Issue和Pull Request来改进这个项目。

## 参考资料

- [TTYD项目](https://github.com/tsl0922/ttyd)
- [WebSocket协议](https://tools.ietf.org/html/rfc6455)
- [Python websockets库](https://websockets.readthedocs.io/)

## 更新日志

### v1.0.0
- 初始版本发布
- 支持基本的TTYD协议
- 实现用户认证功能
- 添加自动重连机制
- 提供库模式支持
