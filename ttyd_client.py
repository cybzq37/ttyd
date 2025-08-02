#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TTYD WebSocket Terminal Client
一个与ttyd服务端交互的Python客户端，实现类似SSH终端的效果
支持用户名密码认证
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
from typing import Optional, Callable


class TTYDClient:
    """TTYD WebSocket客户端"""
    
    def __init__(self, url: str, username: str = None, password: str = None):
        """
        初始化TTYD客户端
        
        Args:
            url: ttyd服务器URL (例如: ws://localhost:7681)
            username: 用户名 (可选)
            password: 密码 (可选)
        """
        self.url = url
        self.username = username
        self.password = password
        self.websocket = None
        self.running = False
        self.original_settings = None
        
    async def connect(self):
        """连接到ttyd服务器"""
        try:
            # 解析URL并构建WebSocket URL
            parsed_url = urllib.parse.urlparse(self.url)
            ws_scheme = 'wss' if parsed_url.scheme == 'https' else 'ws'
            ws_url = f"{ws_scheme}://{parsed_url.netloc}/ws"
            
            # 准备认证headers
            headers = {}
            if self.username and self.password:
                # 基本认证
                credentials = f"{self.username}:{self.password}"
                encoded_credentials = base64.b64encode(credentials.encode()).decode()
                headers['Authorization'] = f'Basic {encoded_credentials}'
            
            print(f"正在连接到 {ws_url}...")
            
            # 建立WebSocket连接
            self.websocket = await websockets.connect(
                ws_url,
                extra_headers=headers,
                ping_interval=30,
                ping_timeout=10
            )
            
            print("连接成功!")
            return True
            
        except Exception as e:
            print(f"连接失败: {e}")
            return False
    
    def setup_terminal(self):
        """设置终端为原始模式"""
        if sys.stdin.isatty():
            self.original_settings = termios.tcgetattr(sys.stdin.fileno())
            tty.setraw(sys.stdin.fileno())
    
    def restore_terminal(self):
        """恢复终端设置"""
        if self.original_settings:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self.original_settings)
    
    async def send_input(self, data: str):
        """发送输入数据到服务器"""
        if self.websocket:
            try:
                # ttyd协议: 输入数据需要JSON格式
                message = json.dumps(['INPUT', data])
                await self.websocket.send(message)
            except Exception as e:
                print(f"发送数据失败: {e}")
    
    async def handle_server_messages(self):
        """处理来自服务器的消息"""
        try:
            async for message in self.websocket:
                try:
                    # 解析ttyd协议消息
                    data = json.loads(message)
                    
                    if isinstance(data, list) and len(data) >= 2:
                        msg_type = data[0]
                        msg_data = data[1]
                        
                        if msg_type == 'OUTPUT':
                            # 输出数据到终端
                            sys.stdout.write(msg_data)
                            sys.stdout.flush()
                        elif msg_type == 'SET_WINDOW_TITLE':
                            # 设置窗口标题
                            print(f"\033]0;{msg_data}\007", end='')
                        elif msg_type == 'PING':
                            # 响应ping
                            pong_message = json.dumps(['PONG'])
                            await self.websocket.send(pong_message)
                        
                except json.JSONDecodeError:
                    # 可能是纯文本消息
                    sys.stdout.write(message)
                    sys.stdout.flush()
                    
        except websockets.exceptions.ConnectionClosed:
            print("\n连接已断开")
            self.running = False
        except Exception as e:
            print(f"\n处理消息时出错: {e}")
            self.running = False
    
    async def handle_user_input(self):
        """处理用户输入"""
        while self.running:
            try:
                # 检查是否有输入可读
                if select.select([sys.stdin], [], [], 0.1)[0]:
                    char = sys.stdin.read(1)
                    
                    # 处理特殊按键
                    if ord(char) == 3:  # Ctrl+C
                        await self.send_input('\x03')
                    elif ord(char) == 4:  # Ctrl+D
                        await self.send_input('\x04')
                    elif ord(char) == 26:  # Ctrl+Z
                        await self.send_input('\x1a')
                    else:
                        await self.send_input(char)
                
                await asyncio.sleep(0.01)  # 短暂休眠避免占用过多CPU
                
            except Exception as e:
                print(f"\n输入处理出错: {e}")
                break
    
    async def send_resize_signal(self, cols: int, rows: int):
        """发送终端大小变化信号"""
        if self.websocket:
            try:
                resize_message = json.dumps(['RESIZE', {'cols': cols, 'rows': rows}])
                await self.websocket.send(resize_message)
            except Exception as e:
                print(f"发送窗口大小变化信号失败: {e}")
    
    def handle_sigwinch(self, signum, frame):
        """处理终端大小变化信号"""
        try:
            import struct
            import fcntl
            
            # 获取当前终端大小
            s = struct.pack('HHHH', 0, 0, 0, 0)
            t = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, s)
            rows, cols = struct.unpack('HHHH', t)[:2]
            
            # 创建异步任务发送大小变化信号
            if self.websocket and not self.websocket.closed:
                asyncio.create_task(self.send_resize_signal(cols, rows))
                
        except Exception as e:
            print(f"处理窗口大小变化时出错: {e}")
    
    async def run(self):
        """运行客户端"""
        # 连接到服务器
        if not await self.connect():
            return False
        
        self.running = True
        
        try:
            # 设置终端
            self.setup_terminal()
            
            # 设置信号处理器
            signal.signal(signal.SIGWINCH, self.handle_sigwinch)
            
            # 发送初始终端大小
            try:
                import struct
                import fcntl
                s = struct.pack('HHHH', 0, 0, 0, 0)
                t = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, s)
                rows, cols = struct.unpack('HHHH', t)[:2]
                await self.send_resize_signal(cols, rows)
            except:
                # 如果获取终端大小失败，使用默认值
                await self.send_resize_signal(80, 24)
            
            print("终端会话已建立。按 Ctrl+C 退出。\n")
            
            # 并发处理服务器消息和用户输入
            await asyncio.gather(
                self.handle_server_messages(),
                self.handle_user_input()
            )
            
        except KeyboardInterrupt:
            print("\n用户中断，正在退出...")
        except Exception as e:
            print(f"\n运行时出错: {e}")
        finally:
            # 清理资源
            await self.cleanup()
    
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
        description='TTYD WebSocket Terminal Client',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例用法:
  %(prog)s ws://localhost:7681
  %(prog)s https://example.com:8080 -u admin -p password
  %(prog)s ws://192.168.1.100:7681 --username user
        '''
    )
    
    parser.add_argument('url', help='TTYD服务器URL (例如: ws://localhost:7681)')
    parser.add_argument('-u', '--username', help='用户名')
    parser.add_argument('-p', '--password', help='密码')
    parser.add_argument('--no-auth', action='store_true', help='不使用认证')
    
    args = parser.parse_args()
    
    # 处理认证信息
    username = args.username
    password = args.password
    
    if not args.no_auth:
        if not username:
            username = input("用户名: ")
        
        if not password and username:
            password = getpass.getpass("密码: ")
    
    # 创建并运行客户端
    client = TTYDClient(args.url, username, password)
    
    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"程序执行出错: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()