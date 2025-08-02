#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TTYD客户端测试脚本
用于测试和验证客户端功能
"""

import asyncio
import sys
import time
from ttyd_lib import create_ttyd_client, TTYDConfig, TTYDClientLib


async def test_basic_connection():
    """测试基本连接功能"""
    print("测试基本连接...")
    
    def on_output(text):
        print(f"输出: {repr(text)}")
    
    def on_connect():
        print("✅ 连接成功!")
    
    def on_disconnect():
        print("❌ 连接断开")
    
    def on_error(error):
        print(f"❌ 错误: {error}")
    
    client = await create_ttyd_client(
        url="ws://localhost:7681",
        username="admin",
        password="password"
    )
    
    client.on_output = on_output
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_error = on_error
    
    # 尝试连接
    if await client.connect():
        print("✅ 连接测试通过")
        
        # 发送测试命令
        await client.send_input("echo 'Hello TTYD!'\n")
        
        # 等待响应
        await asyncio.sleep(2)
        
        # 断开连接
        await client.disconnect()
        return True
    else:
        print("❌ 连接测试失败")
        return False


async def test_commands():
    """测试命令执行"""
    print("\n测试命令执行...")
    
    output_buffer = []
    
    def on_output(text):
        output_buffer.append(text)
        print(text, end='')
    
    client = await create_ttyd_client(
        url="ws://localhost:7681",
        timeout=10
    )
    
    client.on_output = on_output
    
    try:
        if await client.connect():
            # 测试命令列表
            test_commands = [
                "whoami\n",
                "pwd\n",
                "echo 'Test successful!'\n",
                "date\n"
            ]
            
            for cmd in test_commands:
                print(f"执行命令: {cmd.strip()}")
                await client.send_input(cmd)
                await asyncio.sleep(1)  # 等待命令执行
            
            print("✅ 命令执行测试通过")
            return True
            
    except Exception as e:
        print(f"❌ 命令执行测试失败: {e}")
        return False
    finally:
        await client.disconnect()


async def test_resize():
    """测试窗口大小调整"""
    print("\n测试窗口大小调整...")
    
    client = await create_ttyd_client(url="ws://localhost:7681")
    
    try:
        if await client.connect():
            # 测试不同的窗口大小
            sizes = [(80, 24), (120, 30), (100, 25)]
            
            for cols, rows in sizes:
                print(f"设置窗口大小: {cols}x{rows}")
                await client.send_resize(cols, rows)
                await asyncio.sleep(0.5)
            
            print("✅ 窗口大小调整测试通过")
            return True
            
    except Exception as e:
        print(f"❌ 窗口大小调整测试失败: {e}")
        return False
    finally:
        await client.disconnect()


async def test_stats():
    """测试统计功能"""
    print("\n测试统计功能...")
    
    client = await create_ttyd_client(url="ws://localhost:7681")
    
    try:
        if await client.connect():
            # 发送一些命令生成统计数据
            await client.send_input("echo 'stats test'\n")
            await asyncio.sleep(1)
            
            # 获取统计信息
            stats = client.get_stats()
            
            print("统计信息:")
            for key, value in stats.items():
                if key == 'uptime' and value:
                    print(f"  {key}: {value:.2f}秒")
                else:
                    print(f"  {key}: {value}")
            
            # 验证统计数据
            if stats['messages_sent'] > 0 and stats['bytes_sent'] > 0:
                print("✅ 统计功能测试通过")
                return True
            else:
                print("❌ 统计数据不正确")
                return False
                
    except Exception as e:
        print(f"❌ 统计功能测试失败: {e}")
        return False
    finally:
        await client.disconnect()


async def test_error_handling():
    """测试错误处理"""
    print("\n测试错误处理...")
    
    # 测试连接到不存在的服务
    client = await create_ttyd_client(
        url="ws://localhost:9999",  # 不存在的端口
        timeout=5
    )
    
    error_caught = False
    
    def on_error(error):
        nonlocal error_caught
        error_caught = True
        print(f"捕获到预期错误: {error}")
    
    client.on_error = on_error
    
    # 尝试连接（应该失败）
    result = await client.connect()
    
    if not result or error_caught:
        print("✅ 错误处理测试通过")
        return True
    else:
        print("❌ 错误处理测试失败")
        return False


async def run_all_tests():
    """运行所有测试"""
    print("开始运行TTYD客户端测试...")
    print("=" * 50)
    
    tests = [
        ("基本连接", test_basic_connection),
        ("命令执行", test_commands),
        ("窗口大小调整", test_resize),
        ("统计功能", test_stats),
        ("错误处理", test_error_handling),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        try:
            result = await test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"❌ {test_name}测试异常: {e}")
            results.append((test_name, False))
    
    # 输出测试结果
    print("\n" + "=" * 50)
    print("测试结果汇总:")
    
    passed = 0
    total = len(results)
    
    for test_name, result in results:
        status = "✅ 通过" if result else "❌ 失败"
        print(f"  {test_name}: {status}")
        if result:
            passed += 1
    
    print(f"\n总计: {passed}/{total} 个测试通过")
    
    if passed == total:
        print("🎉 所有测试都通过了!")
        return True
    else:
        print("⚠️  有测试失败，请检查配置和网络连接")
        return False


def print_test_info():
    """打印测试信息"""
    print("TTYD客户端测试脚本")
    print("=" * 50)
    print("使用前请确保:")
    print("1. 已安装依赖: pip install websockets")
    print("2. TTYD服务正在运行: ttyd -c admin:password bash")
    print("3. 服务地址为: ws://localhost:7681")
    print("4. 或修改测试脚本中的连接参数")
    print("=" * 50)


async def main():
    """主函数"""
    print_test_info()
    
    if len(sys.argv) > 1:
        if sys.argv[1] == "--help":
            print("\n用法:")
            print("  python test_client.py          # 运行所有测试")
            print("  python test_client.py --help   # 显示帮助")
            return
    
    try:
        success = await run_all_tests()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n测试被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"测试运行异常: {e}")
        sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())