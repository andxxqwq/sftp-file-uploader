"""
SFTP 客户端封装模块
提供 SSH 连接、SFTP 上传、进度回调、取消支持等功能
"""

import os
import time
import paramiko
from typing import Callable, Optional


class SftpClient:
    """基于 paramiko 的 SFTP 上传客户端"""

    def __init__(self):
        self.ssh: Optional[paramiko.SSHClient] = None
        self.sftp: Optional[paramiko.SFTPClient] = None
        self._cancelled = False

    def connect(self, hostname: str, username: str, password: str, port: int = 22, timeout: int = 10):
        """建立 SSH/SFTP 连接"""
        self.ssh = paramiko.SSHClient()
        self.ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        self.ssh.connect(
            hostname=hostname,
            port=port,
            username=username,
            password=password,
            timeout=timeout,
            look_for_keys=False,
            allow_agent=False,
        )
        self.sftp = self.ssh.open_sftp()
        self._cancelled = False

    def disconnect(self):
        """关闭连接"""
        if self.sftp:
            try:
                self.sftp.close()
            except Exception:
                pass
            self.sftp = None
        if self.ssh:
            try:
                self.ssh.close()
            except Exception:
                pass
            self.ssh = None

    def ensure_remote_dir(self, remote_dir: str):
        """递归创建远程目录"""
        if not remote_dir or remote_dir == "/":
            return
        try:
            self.sftp.stat(remote_dir)
        except FileNotFoundError:
            parent = os.path.dirname(remote_dir.rstrip("/"))
            if parent and parent != remote_dir:
                self.ensure_remote_dir(parent)
            self.sftp.mkdir(remote_dir)

    def cancel(self):
        """标记取消上传"""
        self._cancelled = True

    def reset_cancel(self):
        """重置取消标记"""
        self._cancelled = False

    def is_cancelled(self) -> bool:
        return self._cancelled

    def upload_file(
        self,
        local_path: str,
        remote_dir: str,
        progress_callback: Optional[Callable[[int, int, float], None]] = None,
    ) -> bool:
        """
        上传单个文件
        :param local_path: 本地文件绝对路径
        :param remote_dir: 远程目标目录
        :param progress_callback: 回调函数(已传字节, 总字节, 瞬时速度B/s)
        :return: 是否成功
        """
        if self._cancelled:
            return False

        filename = os.path.basename(local_path)
        remote_path = remote_dir.rstrip("/") + "/" + filename
        total_size = os.path.getsize(local_path)

        self.ensure_remote_dir(remote_dir)

        # 用于计算速度的本地状态
        state = {"last_time": time.time(), "last_bytes": 0, "speed": 0.0}

        def _callback(sent_bytes, _total_bytes):
            if self._cancelled:
                raise InterruptedError("用户取消上传")
            now = time.time()
            delta = now - state["last_time"]
            if delta >= 0.5 or sent_bytes == total_size:
                bytes_diff = sent_bytes - state["last_bytes"]
                if delta > 0:
                    state["speed"] = bytes_diff / delta
                state["last_time"] = now
                state["last_bytes"] = sent_bytes
                if progress_callback:
                    progress_callback(sent_bytes, total_size, state["speed"])

        try:
            self.sftp.put(local_path, remote_path, callback=_callback, confirm=True)
            # 确保最终回调
            if progress_callback:
                progress_callback(total_size, total_size, 0.0)
            return True
        except InterruptedError:
            # 用户取消，尝试清理不完整文件
            try:
                self.sftp.remove(remote_path)
            except Exception:
                pass
            return False
        except Exception:
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
