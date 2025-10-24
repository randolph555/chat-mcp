#!/usr/bin/env python3
"""
MCP macOS Enhanced Tools - 强大的本地计算机操作能力
支持：应用控制、AppleScript、剪贴板、截图、通知、文件搜索等
"""

import subprocess
import os
import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from fastmcp import FastMCP

# 加载工具配置
def load_enabled_tools():
    """加载启用的工具列表"""
    config_path = os.path.join(os.path.dirname(__file__), 'tools_config.json')
    
    if not os.path.exists(config_path):
        return None  # 默认全部启用
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        enabled = set()
        for category, tools in config.get('enabled_tools', {}).items():
            for tool_name, is_enabled in tools.items():
                if is_enabled:
                    enabled.add(tool_name)
        
        return enabled
    except Exception as e:
        print(f"⚠️  加载工具配置失败: {e}，使用默认配置（全部启用）")
        return None

# 加载配置
ENABLED_TOOLS = load_enabled_tools()

def tool_enabled(func_name: str) -> bool:
    """检查工具是否启用"""
    if ENABLED_TOOLS is None:
        return True
    return func_name in ENABLED_TOOLS

# Initialize FastMCP server
mcp = FastMCP("macOS Tools", version="1.0.0")


# ============================================================
# 应用程序控制
# ============================================================

@mcp.tool(name="打开应用")
def open_application(app_name: str, new_window: bool = False) -> dict:
    """
    🚀 打开应用 - 启动Mac上的任意应用程序
    
    Args:
        app_name: 应用名称，如 "Safari", "Chrome", "VSCode", "微信"
        new_window: 是否打开新窗口（默认 False）
        
    Returns:
        操作结果
        
    Examples:
        - open_application("Safari")
        - open_application("Google Chrome", new_window=True)
        - open_application("微信")  # 自动转换为 "WeChat"
        - open_application("vscode")  # 自动转换为 "Visual Studio Code"
    
    Note:
        支持中文应用名称，会自动转换为英文名称
    """
    try:
        # 中文名称映射
        name_mapping = {
            "微信": "WeChat",
            "钉钉": "DingTalk",
            "企业微信": "WeCom",
            "网易云音乐": "NeteaseMusic",
            "百度网盘": "BaiduNetdisk",
            "迅雷": "Thunder",
            "有道词典": "YoudaoDict",
            "记事本": "Notes",
            "备忘录": "Notes",
            "邮件": "Mail",
            "音乐": "Music",
            "播客": "Podcasts",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "chrome": "Google Chrome"
        }
        
        # 转换中文名称
        original_name = app_name
        if app_name in name_mapping:
            app_name = name_mapping[app_name]
            print(f"🔄 自动转换: {original_name} -> {app_name}")
        
        cmd = ["open", "-a", app_name]
        if new_window:
            cmd.append("-n")
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        
        if result.returncode == 0:
            return {
                "success": True,
                "message": f"✅ 已打开应用：{app_name}" + (f"（原名：{original_name}）" if original_name != app_name else ""),
                "app_name": app_name,
                "original_name": original_name
            }
        else:
            # 打开失败，尝试搜索建议
            error_msg = result.stderr.strip()
            
            # 尝试在 /Applications 查找类似名称
            apps_dir = Path("/Applications")
            suggestions = []
            if apps_dir.exists():
                search_lower = app_name.lower()
                for app_path in apps_dir.glob("*.app"):
                    app_stem = app_path.stem
                    if search_lower in app_stem.lower() or app_stem.lower() in search_lower:
                        suggestions.append(app_stem)
            
            return {
                "success": False,
                "error": f"❌ 无法打开应用 '{app_name}'",
                "details": error_msg,
                "original_name": original_name,
                "suggestions": suggestions[:5] if suggestions else None,
                "hint": "尝试使用 find_application_name 工具查找正确的应用名称"
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="关闭应用")
def quit_application(app_name: str) -> dict:
    """❌ 关闭应用 - 退出指定的Mac应用程序
    
    Args:
        app_name: 应用名称
        
    Returns:
        操作结果
    """
    try:
        script = f'tell application "{app_name}" to quit'
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            return {
                "success": True,
                "message": f"已退出应用：{app_name}"
            }
        else:
            return {
                "success": False,
                "error": result.stderr
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="运行中的应用")
def list_running_applications() -> dict:
    """📱 运行中的应用 - 查看所有正在运行的程序
    
    Returns:
        运行中的应用列表
    """
    try:
        script = '''
        tell application "System Events"
            set appList to name of every application process whose background only is false
        end tell
        return appList
        '''
        
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            apps = result.stdout.strip().split(", ")
            return {
                "success": True,
                "applications": apps,
                "count": len(apps)
            }
        else:
            return {"success": False, "error": result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="查找应用")
def find_application_name(search_term: str) -> dict:
    """🔍 查找应用 - 搜索Mac上安装的应用程序
    
    Args:
        search_term: 搜索关键词，如 "微信"、"wechat"、"chrome"
        
    Returns:
        匹配的应用列表及其正确名称
        
    Examples:
        - find_application_name("微信") -> 找到 "WeChat"
        - find_application_name("chrome") -> 找到 "Google Chrome"
        - find_application_name("vscode") -> 找到 "Visual Studio Code"
    """
    try:
        # 常见应用的名称映射（中文 -> 英文）
        common_apps = {
            "微信": "WeChat",
            "钉钉": "DingTalk", 
            "企业微信": "WeCom",
            "QQ": "QQ",
            "网易云音乐": "NeteaseMusic",
            "搜狗输入法": "Sogou Input",
            "百度网盘": "BaiduNetdisk",
            "迅雷": "Thunder",
            "有道词典": "YoudaoDict",
            "chrome": "Google Chrome",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "记事本": "Notes",
            "备忘录": "Notes",
            "邮件": "Mail",
            "音乐": "Music",
            "播客": "Podcasts",
            "safari": "Safari",
            "firefox": "Firefox",
            "edge": "Microsoft Edge"
        }
        
        # 搜索匹配的应用
        matches = []
        search_lower = search_term.lower()
        
        # 检查常见映射
        for key, value in common_apps.items():
            if search_term in key or search_lower in key.lower() or search_lower in value.lower():
                matches.append({
                    "search_key": key,
                    "app_name": value,
                    "confidence": "high"
                })
        
        # 在 /Applications 目录搜索
        apps_dir = Path("/Applications")
        if apps_dir.exists():
            for app_path in apps_dir.glob("*.app"):
                app_name = app_path.stem  # 去掉 .app 后缀
                if search_lower in app_name.lower():
                    # 避免重复
                    if not any(m["app_name"] == app_name for m in matches):
                        matches.append({
                            "search_key": search_term,
                            "app_name": app_name,
                            "confidence": "medium",
                            "path": str(app_path)
                        })
        
        if matches:
            return {
                "success": True,
                "query": search_term,
                "matches": matches,
                "count": len(matches),
                "suggestion": matches[0]["app_name"] if matches else None
            }
        else:
            return {
                "success": False,
                "query": search_term,
                "message": f"未找到匹配 '{search_term}' 的应用",
                "hint": "尝试使用英文名称，如 'WeChat' 而不是 '微信'"
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# AppleScript 执行（超强大）
# ============================================================

@mcp.tool(name="执行AppleScript")
def execute_applescript(script: str) -> dict:
    """⚙️ 执行AppleScript - 运行自定义Mac自动化脚本
    
    Args:
        script: AppleScript 代码
        
    Returns:
        执行结果
        
    Examples:
        - 打开 Safari 并访问网页：
          tell application "Safari" to open location "https://example.com"
        
        - 发送 iMessage：
          tell application "Messages" to send "Hello" to buddy "Contact Name"
        
        - 在 Finder 中打开文件夹：
          tell application "Finder" to open folder "Desktop" of home
    
    Note:
        AppleScript 可以控制几乎所有 macOS 应用，非常强大！
    """
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        return {
            "success": result.returncode == 0,
            "output": result.stdout.strip() if result.stdout else None,
            "error": result.stderr if result.stderr else None,
            "return_code": result.returncode
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "脚本执行超时（10秒）"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 剪贴板操作
# ============================================================

@mcp.tool(name="读取剪贴板")
def get_clipboard() -> dict:
    """
    📋 读取剪贴板 - 获取当前复制的内容
    
    Returns:
        剪贴板内容
    """
    try:
        result = subprocess.run(
            ["pbpaste"],
            capture_output=True,
            text=True,
            timeout=2
        )
        
        return {
            "success": True,
            "content": result.stdout,
            "length": len(result.stdout)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="复制到剪贴板")
def set_clipboard(content: str) -> dict:
    """
    📋 复制到剪贴板 - 将内容复制到剪贴板
    
    Args:
        content: 要复制到剪贴板的内容
        
    Returns:
        操作结果
    """
    try:
        subprocess.run(
            ["pbcopy"],
            input=content,
            text=True,
            timeout=2
        )
        
        return {
            "success": True,
            "message": "已复制到剪贴板",
            "length": len(content)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 系统信息
# ============================================================

@mcp.tool(name="系统信息")
def get_system_info() -> dict:
    """
    💻 系统信息 - 查看CPU/内存/磁盘状态
    
    Returns:
        系统信息详情
    """
    try:
        # macOS 版本
        sw_vers = subprocess.run(["sw_vers"], capture_output=True, text=True)
        
        # CPU 信息
        cpu_info = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True
        )
        
        # 内存信息
        mem_info = subprocess.run(["vm_stat"], capture_output=True, text=True)
        
        # 磁盘信息
        disk_info = subprocess.run(["df", "-h", "/"], capture_output=True, text=True)
        
        return {
            "success": True,
            "macos_version": sw_vers.stdout.strip(),
            "cpu": cpu_info.stdout.strip(),
            "memory_stats": mem_info.stdout[:500],  # 截取前500字符
            "disk": disk_info.stdout.strip()
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="电池状态")
def get_battery_status() -> dict:
    """🔋 电池状态 - 查看Mac电量和充电状态
    
    Returns:
        电池信息
    """
    try:
        result = subprocess.run(
            ["pmset", "-g", "batt"],
            capture_output=True,
            text=True,
            timeout=2
        )
        
        return {
            "success": True,
            "battery_info": result.stdout.strip()
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 文件搜索（Spotlight）
# ============================================================

@mcp.tool(name="文件搜索")
def spotlight_search(query: str, max_results: int = 20, kind: Optional[str] = None) -> dict:
    """
    🔍 文件搜索 - 用Spotlight全局搜索文件
    
    Args:
        query: 搜索关键词
        max_results: 最大结果数（默认20）
        kind: 文件类型过滤，如 "document", "image", "pdf", "folder"
        
    Returns:
        搜索结果列表
        
    Examples:
        - spotlight_search("项目文档")
        - spotlight_search("screenshot", kind="image")
        - spotlight_search("report.pdf")
    """
    try:
        cmd = ["mdfind"]
        
        # 添加类型过滤
        if kind:
            kind_map = {
                "document": "kMDItemContentTypeTree == 'public.content'",
                "image": "kMDItemContentTypeTree == 'public.image'",
                "pdf": "kMDItemContentTypeTree == 'com.adobe.pdf'",
                "folder": "kMDItemContentType == 'public.folder'"
            }
            if kind in kind_map:
                cmd.extend(["-onlyin", str(Path.home()), kind_map[kind] + " &&"])
        
        cmd.append(query)
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            files = result.stdout.strip().split('\n')
            files = [f for f in files if f][:max_results]
            
            return {
                "success": True,
                "results": files,
                "count": len(files),
                "query": query
            }
        else:
            return {"success": False, "error": result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 截图
# ============================================================

@mcp.tool(name="截图")
def take_screenshot(save_path: Optional[str] = None, interactive: bool = False) -> dict:
    """
    📸 截图 - 截取屏幕并保存
    
    Args:
        save_path: 保存路径（可选，默认桌面）
        interactive: 是否交互式选择区域（默认 False，截取全屏）
        
    Returns:
        截图文件路径
        
    Note:
        如果 interactive=True，用户需要手动选择截图区域
    """
    try:
        if not save_path:
            desktop = Path.home() / "Desktop"
            from datetime import datetime
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = str(desktop / f"screenshot_{timestamp}.png")
        
        cmd = ["screencapture"]
        if interactive:
            cmd.append("-i")  # 交互式
        cmd.append(save_path)
        
        result = subprocess.run(cmd, timeout=30)
        
        if result.returncode == 0:
            return {
                "success": True,
                "file_path": save_path,
                "message": "截图已保存"
            }
        else:
            return {"success": False, "error": "截图失败"}
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "截图超时（可能用户取消了）"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 通知
# ============================================================

@mcp.tool(name="系统通知")
def send_notification(title: str, message: str, subtitle: Optional[str] = None) -> dict:
    """
    🔔 系统通知 - 发送macOS桌面通知
    
    Args:
        title: 通知标题
        message: 通知内容
        subtitle: 副标题（可选）
        
    Returns:
        操作结果
        
    Note:
        - 自动转义特殊字符
        - 消息长度限制为200字符（macOS通知限制）
        - 超长内容会自动截断并添加"..."
    """
    try:
        # 转义特殊字符（双引号、反斜杠、换行符）
        def escape_text(text):
            if not text:
                return ""
            return text.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ').replace('\r', ' ')
        
        # 限制长度（macOS通知有长度限制，约256字符）
        max_length = 200
        if len(message) > max_length:
            message = message[:max_length] + "..."
        
        title_escaped = escape_text(title)
        message_escaped = escape_text(message)
        subtitle_escaped = escape_text(subtitle) if subtitle else None
        
        if subtitle_escaped:
            script = f'display notification "{message_escaped}" with title "{title_escaped}" subtitle "{subtitle_escaped}"'
        else:
            script = f'display notification "{message_escaped}" with title "{title_escaped}"'
        
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=2
        )
        
        if result.returncode == 0:
            return {
                "success": True,
                "message": "通知已发送"
            }
        else:
            return {
                "success": False,
                "message": "通知发送失败",
                "error": result.stderr.strip() if result.stderr else "未知错误"
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 浏览器控制
# ============================================================

@mcp.tool(name="打开网址")
def open_url(url: str, browser: str = "default") -> dict:
    """🌐 打开网址 - 在浏览器中打开指定URL
    
    Args:
        url: 要打开的网址
        browser: 浏览器名称，如 "Safari", "Google Chrome", "Firefox"
               默认 "default" 使用系统默认浏览器
        
    Returns:
        操作结果
    """
    try:
        if browser == "default":
            cmd = ["open", url]
        else:
            cmd = ["open", "-a", browser, url]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        
        return {
            "success": result.returncode == 0,
            "message": f"已在 {browser} 中打开：{url}",
            "url": url,
            "browser": browser
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 文件操作增强
# ============================================================

@mcp.tool(name="在Finder中打开")
def open_in_finder(path: str) -> dict:
    """📁 在Finder中打开 - 显示文件或文件夹位置
    
    Args:
        path: 文件或文件夹路径（支持 ~ 符号）
        
    Returns:
        操作结果
    """
    try:
        # 展开用户路径（~ -> /Users/username）
        expanded_path = str(Path(path).expanduser().resolve())
        
        result = subprocess.run(
            ["open", "-R", expanded_path],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            return {
                "success": True,
                "message": f"已在 Finder 中显示：{expanded_path}"
            }
        else:
            return {
                "success": False,
                "error": result.stderr or "打开失败",
                "path": expanded_path
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="移到废纸篓")
def move_to_trash(path: str) -> dict:
    """🗑️ 移到废纸篓 - 删除文件但可恢复
    
    Args:
        path: 文件或文件夹路径（支持 ~ 符号）
        
    Returns:
        操作结果
    """
    try:
        # 展开用户路径
        expanded_path = str(Path(path).expanduser().resolve())
        
        # 检查路径是否存在
        if not Path(expanded_path).exists():
            return {
                "success": False,
                "error": f"路径不存在：{expanded_path}"
            }
        
        script = f'''
        tell application "Finder"
            move POSIX file "{expanded_path}" to trash
        end tell
        '''
        
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            return {
                "success": True,
                "message": f"已移到废纸篓：{expanded_path}"
            }
        else:
            return {
                "success": False,
                "error": result.stderr or "移动失败"
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 进程管理
# ============================================================

@mcp.tool(name="系统进程")
def list_processes(filter_name: Optional[str] = None) -> dict:
    """⚙️ 系统进程 - 查看正在运行的所有进程
    
    Args:
        filter_name: 过滤进程名（可选）
        
    Returns:
        进程列表
    """
    try:
        cmd = ["ps", "aux"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        
        lines = result.stdout.split('\n')
        processes = []
        
        for line in lines[1:]:  # 跳过标题行
            if not line.strip():
                continue
            
            if filter_name and filter_name.lower() not in line.lower():
                continue
            
            parts = line.split(None, 10)
            if len(parts) >= 11:
                processes.append({
                    "user": parts[0],
                    "pid": parts[1],
                    "cpu": parts[2],
                    "mem": parts[3],
                    "command": parts[10]
                })
        
        # 限制返回数量
        processes = processes[:50]
        
        return {
            "success": True,
            "processes": processes,
            "count": len(processes)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 网络操作
# ============================================================

@mcp.tool(name="网络信息")
def get_network_info() -> dict:
    """📶 网络信息 - 查看网络连接和IP地址
    
    Returns:
        网络信息
    """
    try:
        # IP 地址
        ifconfig = subprocess.run(
            ["ifconfig", "en0"],
            capture_output=True,
            text=True,
            timeout=2
        )
        
        # Wi-Fi 信息
        wifi = subprocess.run(
            ["/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport", "-I"],
            capture_output=True,
            text=True,
            timeout=2
        )
        
        return {
            "success": True,
            "network_interface": ifconfig.stdout[:500],
            "wifi_info": wifi.stdout[:500] if wifi.returncode == 0 else "无 Wi-Fi 信息"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 快捷操作
# ============================================================

@mcp.tool(name="发送微信钉钉消息")
def send_message_to_app(app_name: str, contact_name: str, message: str, search_shortcut: str = "cmd+k") -> dict:
    """
    📱 发送微信/钉钉消息 - 自动发送消息给指定联系人
    
    Args:
        app_name: 应用名称（"DingTalk", "WeChat", "Slack" 等）
        contact_name: 联系人或群组名称
        message: 要发送的消息内容
        search_shortcut: 搜索快捷键（默认 "cmd+k"）
        
    Returns:
        操作结果
        
    Examples:
        - send_message_to_app("DingTalk", "张三", "你好")
        - send_message_to_app("WeChat", "工作群", "会议开始了")
        
    Note:
        - 需要授予终端"辅助功能"权限
        - 第一次使用时 macOS 会弹出权限请求
        - 适用于大多数聊天应用（钉钉、微信、Slack、Teams 等）
    """
    try:
        # 应用名称映射
        app_mapping = {
            "钉钉": "DingTalk",
            "微信": "WeChat",
            "企业微信": "WeCom"
        }
        
        if app_name in app_mapping:
            app_name = app_mapping[app_name]
        
        # 根据应用自动选择正确的搜索快捷键
        if app_name == "DingTalk":
            # 钉钉使用 Cmd+F
            search_shortcut = "cmd+f"
        elif app_name == "WeChat":
            # 微信使用 Cmd+F
            search_shortcut = "cmd+f"
        
        # 解析快捷键
        if search_shortcut == "cmd+k":
            shortcut_keys = "command down"
            shortcut_key = "k"
        elif search_shortcut == "cmd+f":
            shortcut_keys = "command down"
            shortcut_key = "f"
        else:
            shortcut_keys = "command down"
            shortcut_key = "k"
        
        # 根据不同应用调整延迟时间
        if app_name == "WeChat":
            activate_delay = 1.0
            search_delay = 1
            contact_delay = 1
            input_delay = 1
        elif app_name == "DingTalk":
            activate_delay = 1.5
            search_delay = 1.0
            contact_delay = 2.0
            input_delay = 1.2
        else:
            activate_delay = 1.5
            search_delay = 1.0
            contact_delay = 2.0
            input_delay = 1.2
        
        # 使用剪贴板方式输入中文（避免 keystroke 的中文乱码问题）
        # 1. 先保存当前剪贴板
        original_clipboard = subprocess.run(
            ["pbpaste"],
            capture_output=True,
            text=True,
            timeout=2
        ).stdout
        
        try:
            # 2. 激活应用并打开搜索
            script_open_search = f'''
            tell application "{app_name}"
                activate
            end tell
            
            delay {activate_delay}
            
            tell application "System Events"
                tell process "{app_name}"
                    keystroke "{shortcut_key}" using {{{shortcut_keys}}}
                end tell
            end tell
            '''
            
            subprocess.run(
                ["osascript", "-e", script_open_search],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            import time
            time.sleep(search_delay)
            
            # 3. 输入联系人名称（使用剪贴板）
            subprocess.run(
                ["pbcopy"],
                input=contact_name,
                text=True,
                timeout=2
            )
            
            subprocess.run(
                ["osascript", "-e", f'tell application "System Events" to tell process "{app_name}" to keystroke "v" using command down'],
                timeout=5
            )
            
            time.sleep(contact_delay)
            
            # 4. 按回车选择联系人
            subprocess.run(
                ["osascript", "-e", f'tell application "System Events" to tell process "{app_name}" to keystroke return'],
                timeout=5
            )
            
            time.sleep(input_delay)
            
            # 5. 输入消息（使用剪贴板）
            subprocess.run(
                ["pbcopy"],
                input=message,
                text=True,
                timeout=2
            )
            
            subprocess.run(
                ["osascript", "-e", f'tell application "System Events" to tell process "{app_name}" to keystroke "v" using command down'],
                timeout=5
            )
            
            time.sleep(0.5)
            
            # 6. 发送消息
            result = subprocess.run(
                ["osascript", "-e", f'tell application "System Events" to tell process "{app_name}" to keystroke return'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
        finally:
            # 7. 恢复原来的剪贴板内容
            subprocess.run(
                ["pbcopy"],
                input=original_clipboard,
                text=True,
                timeout=2
            )
        
        if result.returncode == 0:
            return {
                "success": True,
                "message": f"✅ 已在 {app_name} 中向 {contact_name} 发送消息",
                "app": app_name,
                "contact": contact_name,
                "sent_message": message
            }
        else:
            error_msg = result.stderr.strip()
            
            # 检查是否是权限问题
            if "not allowed" in error_msg or "permission" in error_msg.lower():
                return {
                    "success": False,
                    "error": "❌ 权限不足",
                    "details": error_msg,
                    "solution": "需要授予辅助功能权限：系统偏好设置 → 安全性与隐私 → 辅助功能 → 添加终端"
                }
            else:
                return {
                    "success": False,
                    "error": f"❌ 发送失败",
                    "details": error_msg,
                    "hint": f"请确保 {app_name} 已安装并正在运行"
                }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "⏱️ 操作超时（15秒）",
            "hint": "应用可能无响应或联系人未找到"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="模拟输入")
def simulate_keystrokes(app_name: str, keystrokes: List[str], delays: Optional[List[float]] = None) -> dict:
    """⌨️ 模拟输入 - 在应用中自动输入文字
    
    Args:
        app_name: 应用名称
        keystrokes: 按键列表，如 ["cmd+k", "张三", "return", "你好", "return"]
        delays: 每个按键后的延迟（秒），默认 [0.5, 1, 0.5, 0.3, 0]
        
    Returns:
        操作结果
        
    Examples:
        # 在钉钉搜索并发消息
        simulate_keystrokes(
            "DingTalk",
            ["cmd+k", "张三", "return", "你好", "return"],
            [0.5, 1, 0.5, 0.3, 0]
        )
    """
    try:
        if not delays:
            delays = [0.5] * len(keystrokes)
        elif len(delays) < len(keystrokes):
            delays.extend([0.5] * (len(keystrokes) - len(delays)))
        
        # 先激活应用
        activate_script = f'tell application "{app_name}" to activate'
        subprocess.run(["osascript", "-e", activate_script], timeout=5)
        
        import time
        time.sleep(1)
        
        # 逐个执行按键
        for keystroke, delay in zip(keystrokes, delays):
            if "+" in keystroke:
                # 快捷键，如 cmd+k
                parts = keystroke.split("+")
                modifiers = " down, ".join(parts[:-1]) + " down"
                key = parts[-1]
                script = f'''
                tell application "System Events"
                    tell process "{app_name}"
                        keystroke "{key}" using {{{modifiers}}}
                    end tell
                end tell
                '''
            elif keystroke == "return":
                script = f'''
                tell application "System Events"
                    tell process "{app_name}"
                        keystroke return
                    end tell
                end tell
                '''
            elif keystroke == "tab":
                script = f'''
                tell application "System Events"
                    tell process "{app_name}"
                        keystroke tab
                    end tell
                end tell
                '''
            else:
                # 普通文本输入
                script = f'''
                tell application "System Events"
                    tell process "{app_name}"
                        keystroke "{keystroke}"
                    end tell
                end tell
                '''
            
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode != 0:
                return {
                    "success": False,
                    "error": f"按键 '{keystroke}' 执行失败",
                    "details": result.stderr
                }
            
            time.sleep(delay)
        
        return {
            "success": True,
            "message": f"✅ 已在 {app_name} 中模拟 {len(keystrokes)} 个按键操作",
            "keystrokes": keystrokes
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="快捷指令")
def quick_action(action: str) -> dict:
    """⚡ 运行快捷指令 - 执行Mac快捷指令自动化
    
    Args:
        action: 操作名称
            - "lock_screen": 锁定屏幕
            - "sleep": 睡眠
            - "empty_trash": 清空废纸篓
            - "show_desktop": 显示桌面
            
    Returns:
        操作结果
    """
    actions = {
        "lock_screen": 'tell application "System Events" to keystroke "q" using {command down, control down}',
        "sleep": 'tell application "System Events" to sleep',
        "empty_trash": 'tell application "Finder" to empty trash',
        "show_desktop": 'tell application "System Events" to key code 103 using {command down}'
    }
    
    if action not in actions:
        return {
            "success": False,
            "error": f"未知操作：{action}",
            "available_actions": list(actions.keys())
        }
    
    try:
        result = subprocess.run(
            ["osascript", "-e", actions[action]],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        return {
            "success": result.returncode == 0,
            "action": action,
            "message": f"已执行：{action}"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ============================================================
# 网页抓取
# ============================================================

@mcp.tool(name="抓取网页内容")
def fetch_webpage(url: str, extract_text: bool = True) -> dict:
    """
    🌐 抓取网页内容 - 获取任意网页的文本内容
    
    Args:
        url: 要抓取的网址
        extract_text: 是否提取纯文本（默认True，会去除HTML标签）
        
    Returns:
        网页内容
        
    Examples:
        - fetch_webpage("https://github.com/trending")
        - fetch_webpage("https://news.ycombinator.com")
        
    Note:
        适合获取数据，AI可以直接分析内容
    """
    try:
        import requests
        from bs4 import BeautifulSoup
        
        # 增强请求头，模拟真实浏览器，避免被反爬
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Connection': 'keep-alive'
        }
        
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        
        if extract_text:
            # 解析HTML并提取文本
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 移除script和style标签
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 获取文本
            text = soup.get_text()
            
            # 清理空白
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = '\n'.join(chunk for chunk in chunks if chunk)
            
            # 限制长度（避免太长）
            max_length = 50000
            if len(text) > max_length:
                text = text[:max_length] + "\n\n...(内容过长，已截断)"
            
            return {
                "success": True,
                "url": url,
                "content": text,
                "length": len(text),
                "type": "text"
            }
        else:
            # 返回HTML
            html = response.text
            if len(html) > 100000:
                html = html[:100000] + "\n\n...(内容过长，已截断)"
            
            return {
                "success": True,
                "url": url,
                "content": html,
                "length": len(html),
                "type": "html"
            }
            
    except ImportError:
        return {
            "success": False,
            "error": "需要安装依赖: pip install requests beautifulsoup4"
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "url": url
        }


@mcp.tool(name="GitHub趋势榜")
def fetch_github_trending(language: str = "", since: str = "daily") -> dict:
    """
    🔥 GitHub趋势榜 - 获取热门开源项目排行
    
    Args:
        language: 编程语言过滤（如 "python", "javascript"，空字符串表示所有语言）
        since: 时间范围 ("daily", "weekly", "monthly")
        
    Returns:
        趋势项目列表
        
    Examples:
        - fetch_github_trending()  # 今天所有语言的趋势
        - fetch_github_trending("python", "weekly")  # 本周Python趋势
    """
    try:
        import requests
        from bs4 import BeautifulSoup
        
        # 构建URL
        url = f"https://github.com/trending/{language}?since={since}"
        
        # 增强请求头，模拟真实浏览器
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Connection': 'keep-alive'
        }
        
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 解析趋势项目
        articles = soup.find_all('article', class_='Box-row')
        
        projects = []
        for i, article in enumerate(articles[:10], 1):  # 只取前10个
            try:
                # 项目名称和链接
                h2 = article.find('h2')
                if not h2:
                    continue
                    
                link = h2.find('a')
                if not link:
                    continue
                
                repo_name = link.get('href', '').strip('/')
                repo_url = f"https://github.com{link.get('href', '')}"
                
                # 描述
                desc_elem = article.find('p', class_='col-9')
                description = desc_elem.get_text().strip() if desc_elem else "无描述"
                
                # Stars
                stars_elem = article.find('span', class_='d-inline-block float-sm-right')
                stars = stars_elem.get_text().strip() if stars_elem else "N/A"
                
                # Language
                lang_elem = article.find('span', attrs={'itemprop': 'programmingLanguage'})
                lang = lang_elem.get_text().strip() if lang_elem else "Unknown"
                
                # Today stars
                today_stars_elem = article.find('span', class_='d-inline-block float-sm-right')
                if today_stars_elem:
                    today_stars_text = today_stars_elem.get_text().strip()
                else:
                    today_stars_text = "N/A"
                
                projects.append({
                    'rank': i,
                    'name': repo_name,
                    'url': repo_url,
                    'description': description,
                    'language': lang,
                    'stars': stars,
                    'today_stars': today_stars_text
                })
                
            except Exception as e:
                continue
        
        return {
            "success": True,
            "url": url,
            "count": len(projects),
            "language": language or "all",
            "since": since,
            "projects": projects
        }
        
    except ImportError:
        return {
            "success": False,
            "error": "需要安装依赖: pip install requests beautifulsoup4"
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool(name="HackerNews热榜")
def fetch_hackernews() -> dict:
    """
    📰 Hacker News热榜 - 获取科技热门文章
    
    Returns:
        热门文章列表（前30条）
        
    Examples:
        - fetch_hackernews()
    """
    try:
        import requests
        from bs4 import BeautifulSoup
        
        url = "https://news.ycombinator.com/"
        
        # 增强请求头，模拟真实浏览器
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Connection': 'keep-alive'
        }
        
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 解析文章列表
        items = soup.find_all('tr', class_='athing')
        
        articles = []
        for i, item in enumerate(items[:30], 1):
            try:
                # 标题和链接
                title_elem = item.find('span', class_='titleline')
                if not title_elem:
                    continue
                
                link_elem = title_elem.find('a')
                if not link_elem:
                    continue
                
                title = link_elem.get_text().strip()
                link = link_elem.get('href', '')
                
                # 如果是相对链接，补全
                if link.startswith('item?id='):
                    link = f"https://news.ycombinator.com/{link}"
                
                # 获取分数和评论（在下一个tr中）
                next_row = item.find_next_sibling('tr')
                score = "N/A"
                comments = "N/A"
                
                if next_row:
                    score_elem = next_row.find('span', class_='score')
                    if score_elem:
                        score = score_elem.get_text().strip()
                    
                    comments_elem = next_row.find_all('a')
                    for a in comments_elem:
                        if 'comment' in a.get_text().lower():
                            comments = a.get_text().strip()
                            break
                
                articles.append({
                    'rank': i,
                    'title': title,
                    'url': link,
                    'score': score,
                    'comments': comments
                })
                
            except Exception as e:
                continue
        
        return {
            "success": True,
            "source": "Hacker News",
            "url": url,
            "count": len(articles),
            "articles": articles
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }





# ============================================================
# 主程序入口
# ============================================================

if __name__ == "__main__":
    # Run the FastMCP server with SSE transport
    import os
    port = int(os.getenv("PORT", "8003"))
    print(f"🚀 Starting macOS Tools MCP Server on port {port}...")
    mcp.run(transport="sse", port=port)



