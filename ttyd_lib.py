#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TTYD Client Library
TTYD客户端库，可供其他项目集成使用
"""

import asyncio
import websockets
import json
import base64
import urllib.parse
import ssl
import time
from typing import Optional, Dict, Any, Callable, Union
from dataclasses import dataclass


@dataclass
class TTYDConfig:
    """TTYD客户端配置"""
    url: str
    username: Optional[str] = None
    password: Optional[str] = None
    verify_ssl: bool = True
    timeout: int = 30
    ping_interval: int = 30
    ping_timeout: int = 10
    max_message_size: int = 1024 * 1024  # 1MB
    max_queue_size: int = 100


class TTYDMessage:
    """TTYD消息类型"""
    INPUT = 'INPUT'
    OUTPUT = 'OUTPUT'
    PING = 'PING'
    PONG = 'PONG'
    RESIZE = 'RESIZE'
    SET_WINDOW_TITLE = 'SET_WINDOW_TITLE'
    SET_PREFERENCES = 'SET_PREFERENCES'


class TTYDClientLib:
    """TTYD客户端库"""
    
    def __init__(self, config: TTYDConfig):
        """
        初始化TTYD客户端库
        
        Args:
            config: 客户端配置
        """
        self.config = config
        self.websocket = None
        self.connected = False
        
        # 回调函数
        self.on_output: Optional[Callable[[str], None]] = None
        self.on_connect: Optional[Callable[[], None]] = None
        self.on_disconnect: Optional[Callable[[], None]] = None
        self.on_error: Optional[Callable[[Exception], None]] = None
        self.on_ping: Optional[Callable[[], None]] = None
        
        # 统计信息
        self.stats = {
            'messages_sent': 0,
            'messages_received': 0,
            'bytes_sent': 0,
            'bytes_received': 0,
            'connect_time': None,
            'last_ping': None
        }
    
    def _get_websocket_url(self) -> str:
        """构建WebSocket URL"""
        parsed_url = urllib.parse.urlparse(self.config.url)
        ws_scheme = 'wss' if parsed_url.scheme in ['https', 'wss'] else 'ws'
        
        path = parsed_url.path.rstrip('/')
        if not path.endswith('/ws'):
            path += '/ws'
        
        return f"{ws_scheme}://{parsed_url.netloc}{path}"
    
    def _get_auth_headers(self) -> Dict[str, str]:
        """获取认证headers"""
        headers = {'User-Agent': 'Python-TTYD-Lib/1.0'}
        
        if self.config.username and self.config.password:
            credentials = f"{self.config.username}:{self.config.password}"
            encoded_credentials = base64.b64encode(credentials.encode()).decode()
            headers['Authorization'] = f'Basic {encoded_credentials}'
        
        return headers
    
    def _create_message(self, msg_type: str, data: Any = None) -> str:
        """创建TTYD消息"""
        if data is None:
            return json.dumps([msg_type])
        return json.dumps([msg_type, data])
    
    def _parse_message(self, message: str) -> tuple:
        """解析TTYD消息"""
        try:
            data = json.loads(message)
            if isinstance(data, list) and len(data) >= 1:
                msg_type = data[0]
                msg_data = data[1] if len(data) > 1 else None
                return msg_type, msg_data
        except json.JSONDecodeError:
            pass
        return None, message
    
    async def connect(self) -> bool:
        """连接到TTYD服务器"""
        try:
            ws_url = self._get_websocket_url()
            headers = self._get_auth_headers()
            
            # SSL配置
            ssl_context = None
            if ws_url.startswith('wss://'):
                ssl_context = ssl.create_default_context()
                if not self.config.verify_ssl:
                    ssl_context.check_hostname = False
                    ssl_context.verify_mode = ssl.CERT_NONE
            
            # 建立WebSocket连接
            self.websocket = await websockets.connect(
                ws_url,
                extra_headers=headers,
                ssl=ssl_context,
                ping_interval=self.config.ping_interval,
                ping_timeout=self.config.ping_timeout,
                timeout=self.config.timeout,
                max_size=self.config.max_message_size,
                max_queue=self.config.max_queue_size
            )
            
            self.connected = True
            self.stats['connect_time'] = time.time()
            
            if self.on_connect:
                self.on_connect()
            
            return True
            
        except Exception as e:
            if self.on_error:
                self.on_error(e)
            return False
    
    async def disconnect(self):
        """断开连接"""
        if self.websocket:
            self.connected = False
            try:
                await self.websocket.close()
            except:
                pass
            
            if self.on_disconnect:
                self.on_disconnect()
    
    async def send_message(self, msg_type: str, data: Any = None):
        """发送消息"""
        if not self.connected or not self.websocket:
            raise RuntimeError("未连接到服务器")
        
        try:
            message = self._create_message(msg_type, data)
            await self.websocket.send(message)
            
            # 更新统计
            self.stats['messages_sent'] += 1
            self.stats['bytes_sent'] += len(message.encode())
            
        except Exception as e:
            if self.on_error:
                self.on_error(e)
            raise
    
    async def send_input(self, text: str):
        """发送输入"""
        await self.send_message(TTYDMessage.INPUT, text)
    
    async def send_resize(self, cols: int, rows: int):
        """发送终端大小变化"""
        await self.send_message(TTYDMessage.RESIZE, {'cols': cols, 'rows': rows})
    
    async def send_pong(self):
        """发送pong响应"""
        await self.send_message(TTYDMessage.PONG)
    
    async def listen(self):
        """监听服务器消息"""
        if not self.connected or not self.websocket:
            raise RuntimeError("未连接到服务器")
        
        try:
            async for message in self.websocket:
                # 更新统计
                self.stats['messages_received'] += 1
                self.stats['bytes_received'] += len(message.encode() if isinstance(message, str) else message)
                
                msg_type, msg_data = self._parse_message(message)
                
                if msg_type == TTYDMessage.OUTPUT:
                    if self.on_output and msg_data:
                        self.on_output(msg_data)
                        
                elif msg_type == TTYDMessage.PING:
                    await self.send_pong()
                    self.stats['last_ping'] = time.time()
                    if self.on_ping:
                        self.on_ping()
                        
                elif msg_type is None:
                    # 纯文本消息
                    if self.on_output and msg_data:
                        self.on_output(msg_data)
                        
        except websockets.exceptions.ConnectionClosed:
            self.connected = False
            if self.on_disconnect:
                self.on_disconnect()
        except Exception as e:
            if self.on_error:
                self.on_error(e)
            raise
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = self.stats.copy()
        if stats['connect_time']:
            stats['uptime'] = time.time() - stats['connect_time']
        return stats
    
    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self.connected and self.websocket and not self.websocket.closed


class TTYDSession:
    """TTYD会话管理器"""
    
    def __init__(self, client: TTYDClientLib):
        """
        初始化会话管理器
        
        Args:
            client: TTYD客户端实例
        """
        self.client = client
        self.running = False
        self.message_queue = asyncio.Queue()
        self.output_buffer = []
        
    async def start(self):
        """启动会话"""
        if not await self.client.connect():
            raise RuntimeError("连接服务器失败")
        
        self.running = True
        
        # 启动消息监听任务
        listen_task = asyncio.create_task(self.client.listen())
        return listen_task
    
    async def stop(self):
        """停止会话"""
        self.running = False
        await self.client.disconnect()
    
    async def send_command(self, command: str):
        """发送命令"""
        await self.client.send_input(command)
    
    async def send_keys(self, keys: str):
        """发送按键序列"""
        await self.client.send_input(keys)
    
    def get_output_buffer(self) -> list:
        """获取输出缓冲区"""
        return self.output_buffer.copy()
    
    def clear_output_buffer(self):
        """清空输出缓冲区"""
        self.output_buffer.clear()


# 便捷函数
async def create_ttyd_client(url: str, username: str = None, password: str = None, 
                           **kwargs) -> TTYDClientLib:
    """
    创建TTYD客户端
    
    Args:
        url: 服务器URL
        username: 用户名
        password: 密码
        **kwargs: 其他配置参数
    
    Returns:
        TTYD客户端实例
    """
    config = TTYDConfig(
        url=url,
        username=username,
        password=password,
        **kwargs
    )
    
    return TTYDClientLib(config)


async def simple_ttyd_connect(url: str, username: str = None, password: str = None,
                            output_callback: Callable[[str], None] = None) -> TTYDClientLib:
    """
    简单的TTYD连接函数
    
    Args:
        url: 服务器URL
        username: 用户名
        password: 密码
        output_callback: 输出回调函数
    
    Returns:
        已连接的TTYD客户端实例
    """
    client = await create_ttyd_client(url, username, password)
    
    if output_callback:
        client.on_output = output_callback
    
    if not await client.connect():
        raise RuntimeError("连接失败")
    
    return client


# 示例用法
async def example_usage():
    """示例用法"""
    
    def on_output(text):
        print(f"收到输出: {text}", end='')
    
    def on_connect():
        print("已连接到服务器")
    
    def on_disconnect():
        print("与服务器断开连接")
    
    def on_error(error):
        print(f"发生错误: {error}")
    
    # 创建客户端
    client = await create_ttyd_client(
        url="ws://localhost:7681",
        username="admin",
        password="password"
    )
    
    # 设置回调
    client.on_output = on_output
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_error = on_error
    
    try:
        # 连接
        if await client.connect():
            # 发送命令
            await client.send_input("ls -la\n")
            
            # 监听消息
            await client.listen()
            
    except KeyboardInterrupt:
        print("用户中断")
    finally:
        await client.disconnect()


if __name__ == '__main__':
    # 运行示例
    asyncio.run(example_usage())