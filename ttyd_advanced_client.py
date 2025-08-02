#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Advanced TTYD WebSocket Terminal Client
高级ttyd客户端，支持完整的ttyd协议功能
"""

import asyncio
import websockets
import json
import base64
import getpass
import sys
import termios
import tty
import select
import signal
import argparse
import urllib.parse
import ssl
import time
import threading
from typing import Optional, Dict, Any


class TTYDProtocol:
    """TTYD协议常量和工具"""
    
    # 消息类型
    INPUT = 'INPUT'
    OUTPUT = 'OUTPUT'
    PING = 'PING'
    PONG = 'PONG'
    RESIZE = 'RESIZE'
    SET_WINDOW_TITLE = 'SET_WINDOW_TITLE'
    SET_PREFERENCES = 'SET_PREFERENCES'
    
    @staticmethod
    def create_message(msg_type: str, data: Any = None) -> str:
        """创建ttyd协议消息"""
        if data is None:
            return json.dumps([msg_type])
        return json.dumps([msg_type, data])
    
    @staticmethod
    def parse_message(message: str) -> tuple:
        """解析ttyd协议消息"""
        try:
            data = json.loads(message)
            if isinstance(data, list) and len(data) >= 1:
                msg_type = data[0]
                msg_data = data[1] if len(data) > 1 else None
                return msg_type, msg_data
        except json.JSONDecodeError:
            pass
        return None, message


class AdvancedTTYDClient:
    """高级TTYD WebSocket客户端"""
    
    def __init__(self, url: str, username: str = None, password: str = None, 
                 verify_ssl: bool = True, timeout: int = 30):
        """
        初始化高级TTYD客户端
        
        Args:
            url: ttyd服务器URL
            username: 用户名
            password: 密码
            verify_ssl: 是否验证SSL证书
            timeout: 连接超时时间
        """
        self.url = url
        self.username = username
        self.password = password
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        
        self.websocket = None
        self.running = False
        self.original_settings = None
        self.terminal_size = (80, 24)  # 默认终端大小
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 5
        self.reconnect_delay = 2
        
        # 性能统计
        self.stats = {
            'messages_sent': 0,
            'messages_received': 0,
            'bytes_sent': 0,
            'bytes_received': 0,
            'start_time': time.time(),
            'last_ping': None,
            'ping_count': 0
        }
    
    def get_websocket_url(self) -> str:
        """构建WebSocket URL"""
        parsed_url = urllib.parse.urlparse(self.url)
        ws_scheme = 'wss' if parsed_url.scheme in ['https', 'wss'] else 'ws'
        
        # 处理路径
        path = parsed_url.path.rstrip('/')
        if not path.endswith('/ws'):
            path += '/ws'
        
        return f"{ws_scheme}://{parsed_url.netloc}{path}"
    
    def get_auth_headers(self) -> Dict[str, str]:
        """获取认证headers"""
        headers = {}
        
        if self.username and self.password:
            credentials = f"{self.username}:{self.password}"
            encoded_credentials = base64.b64encode(credentials.encode()).decode()
            headers['Authorization'] = f'Basic {encoded_credentials}'
        
        # 添加用户代理
        headers['User-Agent'] = 'Python-TTYD-Client/1.0'
        
        return headers
    
    async def connect(self) -> bool:
        """连接到ttyd服务器"""
        ws_url = self.get_websocket_url()
        headers = self.get_auth_headers()
        
        try:
            print(f"正在连接到 {ws_url}...")
            
            # SSL配置
            ssl_context = None
            if ws_url.startswith('wss://'):
                ssl_context = ssl.create_default_context()
                if not self.verify_ssl:
                    ssl_context.check_hostname = False
                    ssl_context.verify_mode = ssl.CERT_NONE
            
            # 建立WebSocket连接
            self.websocket = await websockets.connect(
                ws_url,
                extra_headers=headers,
                ssl=ssl_context,
                ping_interval=30,
                ping_timeout=10,
                timeout=self.timeout,
                max_size=1024*1024,  # 1MB
                max_queue=100
            )
            
            print("连接成功!")
            self.reconnect_attempts = 0
            self.stats['start_time'] = time.time()
            return True
            
        except Exception as e:
            print(f"连接失败: {e}")
            return False
    
    async def reconnect(self) -> bool:
        """重新连接"""
        if self.reconnect_attempts >= self.max_reconnect_attempts:
            print(f"已达到最大重连次数 ({self.max_reconnect_attempts})，停止重连")
            return False
        
        self.reconnect_attempts += 1
        delay = self.reconnect_delay * self.reconnect_attempts
        
        print(f"第 {self.reconnect_attempts} 次重连，等待 {delay} 秒...")
        await asyncio.sleep(delay)
        
        return await self.connect()
    
    def setup_terminal(self):
        """设置终端为原始模式"""
        if sys.stdin.isatty():
            self.original_settings = termios.tcgetattr(sys.stdin.fileno())
            tty.setraw(sys.stdin.fileno())
            
            # 获取初始终端大小
            try:
                import struct
                import fcntl
                s = struct.pack('HHHH', 0, 0, 0, 0)
                t = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, s)
                rows, cols = struct.unpack('HHHH', t)[:2]
                self.terminal_size = (cols, rows)
            except:
                pass
    
    def restore_terminal(self):
        """恢复终端设置"""
        if self.original_settings:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self.original_settings)
    
    async def send_message(self, msg_type: str, data: Any = None):
        """发送消息到服务器"""
        if self.websocket and not self.websocket.closed:
            try:
                message = TTYDProtocol.create_message(msg_type, data)
                await self.websocket.send(message)
                
                # 更新统计
                self.stats['messages_sent'] += 1
                self.stats['bytes_sent'] += len(message.encode())
                
            except Exception as e:
                print(f"发送消息失败: {e}")
    
    async def send_input(self, data: str):
        """发送输入数据"""
        await self.send_message(TTYDProtocol.INPUT, data)
    
    async def send_resize(self, cols: int, rows: int):
        """发送终端大小变化"""
        await self.send_message(TTYDProtocol.RESIZE, {'cols': cols, 'rows': rows})
        self.terminal_size = (cols, rows)
    
    async def send_pong(self):
        """发送pong响应"""
        await self.send_message(TTYDProtocol.PONG)
    
    async def handle_server_messages(self):
        """处理来自服务器的消息"""
        try:
            async for message in self.websocket:
                # 更新接收统计
                self.stats['messages_received'] += 1
                self.stats['bytes_received'] += len(message.encode() if isinstance(message, str) else message)
                
                msg_type, msg_data = TTYDProtocol.parse_message(message)
                
                if msg_type == TTYDProtocol.OUTPUT:
                    # 输出数据到终端
                    if msg_data:
                        sys.stdout.write(msg_data)
                        sys.stdout.flush()
                        
                elif msg_type == TTYDProtocol.SET_WINDOW_TITLE:
                    # 设置窗口标题
                    if msg_data:
                        print(f"\033]0;{msg_data}\007", end='')
                        
                elif msg_type == TTYDProtocol.PING:
                    # 响应ping
                    await self.send_pong()
                    self.stats['last_ping'] = time.time()
                    self.stats['ping_count'] += 1
                    
                elif msg_type is None:
                    # 纯文本消息
                    sys.stdout.write(msg_data)
                    sys.stdout.flush()
                    
        except websockets.exceptions.ConnectionClosed:
            print("\n连接已断开")
            self.running = False
        except Exception as e:
            print(f"\n处理消息时出错: {e}")
            self.running = False
    
    async def handle_user_input(self):
        """处理用户输入"""
        input_buffer = ""
        
        while self.running:
            try:
                # 检查输入
                if select.select([sys.stdin], [], [], 0.01)[0]:
                    char = sys.stdin.read(1)
                    
                    # 处理特殊按键序列
                    if char == '\x1b':  # ESC序列开始
                        # 读取完整的ESC序列
                        escape_sequence = char
                        while True:
                            if select.select([sys.stdin], [], [], 0.1)[0]:
                                next_char = sys.stdin.read(1)
                                escape_sequence += next_char
                                
                                # 常见ESC序列结束字符
                                if next_char in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz~':
                                    break
                            else:
                                break
                        
                        await self.send_input(escape_sequence)
                        
                    elif ord(char) == 3:  # Ctrl+C
                        await self.send_input('\x03')
                    elif ord(char) == 4:  # Ctrl+D
                        await self.send_input('\x04')
                    elif ord(char) == 26:  # Ctrl+Z
                        await self.send_input('\x1a')
                    else:
                        await self.send_input(char)
                
                await asyncio.sleep(0.01)
                
            except Exception as e:
                print(f"\n输入处理出错: {e}")
                break
    
    def handle_sigwinch(self, signum, frame):
        """处理终端大小变化信号"""
        try:
            import struct
            import fcntl
            
            s = struct.pack('HHHH', 0, 0, 0, 0)
            t = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, s)
            rows, cols = struct.unpack('HHHH', t)[:2]
            
            if (cols, rows) != self.terminal_size:
                # 创建异步任务发送大小变化信号
                if self.websocket and not self.websocket.closed:
                    asyncio.create_task(self.send_resize(cols, rows))
                    
        except Exception as e:
            print(f"处理窗口大小变化时出错: {e}")
    
    def print_stats(self):
        """打印连接统计信息"""
        duration = time.time() - self.stats['start_time']
        print(f"\n--- 连接统计 ---")
        print(f"运行时间: {duration:.1f}秒")
        print(f"发送消息: {self.stats['messages_sent']}")
        print(f"接收消息: {self.stats['messages_received']}")
        print(f"发送字节: {self.stats['bytes_sent']:,}")
        print(f"接收字节: {self.stats['bytes_received']:,}")
        print(f"Ping次数: {self.stats['ping_count']}")
        if self.stats['last_ping']:
            print(f"最后ping: {time.time() - self.stats['last_ping']:.1f}秒前")
    
    async def run_with_reconnect(self):
        """运行客户端，支持自动重连"""
        while True:
            try:
                if await self.connect():
                    await self.run_session()
                else:
                    if not await self.reconnect():
                        break
            except KeyboardInterrupt:
                print("\n用户中断")
                break
            except Exception as e:
                print(f"\n会话出错: {e}")
                if not await self.reconnect():
                    break
    
    async def run_session(self):
        """运行单次会话"""
        self.running = True
        
        try:
            # 设置终端
            self.setup_terminal()
            
            # 设置信号处理器
            signal.signal(signal.SIGWINCH, self.handle_sigwinch)
            
            # 发送初始终端大小
            await self.send_resize(*self.terminal_size)
            
            print("终端会话已建立。按 Ctrl+C 退出。")
            
            # 并发处理
            await asyncio.gather(
                self.handle_server_messages(),
                self.handle_user_input()
            )
            
        finally:
            await self.cleanup()
    
    async def run(self):
        """运行客户端"""
        try:
            await self.run_with_reconnect()
        except KeyboardInterrupt:
            print("\n用户中断，正在退出...")
        finally:
            # 打印统计信息
            if self.stats['start_time']:
                self.print_stats()
    
    async def cleanup(self):
        """清理资源"""
        self.running = False
        
        # 恢复终端设置
        self.restore_terminal()
        
        # 关闭WebSocket连接
        if self.websocket:
            try:
                await self.websocket.close()
            except:
                pass


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description='Advanced TTYD WebSocket Terminal Client',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例用法:
  %(prog)s ws://localhost:7681
  %(prog)s https://example.com:8080 -u admin -p password
  %(prog)s wss://secure.example.com --no-verify-ssl
  %(prog)s ws://192.168.1.100:7681 --username user --timeout 60
        '''
    )
    
    parser.add_argument('url', help='TTYD服务器URL')
    parser.add_argument('-u', '--username', help='用户名')
    parser.add_argument('-p', '--password', help='密码')
    parser.add_argument('--no-auth', action='store_true', help='不使用认证')
    parser.add_argument('--no-verify-ssl', action='store_true', help='不验证SSL证书')
    parser.add_argument('--timeout', type=int, default=30, help='连接超时时间（秒）')
    parser.add_argument('--max-reconnect', type=int, default=5, help='最大重连次数')
    parser.add_argument('--reconnect-delay', type=int, default=2, help='重连延迟（秒）')
    
    args = parser.parse_args()
    
    # 处理认证信息
    username = args.username
    password = args.password
    
    if not args.no_auth:
        if not username:
            username = input("用户名: ")
        
        if not password and username:
            password = getpass.getpass("密码: ")
    
    # 创建客户端
    client = AdvancedTTYDClient(
        url=args.url,
        username=username,
        password=password,
        verify_ssl=not args.no_verify_ssl,
        timeout=args.timeout
    )
    
    client.max_reconnect_attempts = args.max_reconnect
    client.reconnect_delay = args.reconnect_delay
    
    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"程序执行出错: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()