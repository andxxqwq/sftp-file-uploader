"""
SFTP 文件上传工具 - GUI 主程序
基于 tkinter + paramiko
"""

import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from sftp_client import SftpClient

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def format_size(size_bytes: int) -> str:
    """人性化文件大小显示"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 ** 3:
        return f"{size_bytes / (1024 ** 2):.1f} MB"
    else:
        return f"{size_bytes / (1024 ** 3):.2f} GB"


def format_speed(speed_bps: float) -> str:
    """人性化速度显示"""
    if speed_bps < 1024:
        return f"{speed_bps:.0f} B/s"
    elif speed_bps < 1024 ** 2:
        return f"{speed_bps / 1024:.1f} KB/s"
    else:
        return f"{speed_bps / (1024 ** 2):.1f} MB/s"


class SftpUploaderApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("SFTP 文件上传工具")
        self.root.geometry("720x560")
        self.root.minsize(640, 480)

        # 配置样式
        self.style = ttk.Style()
        self.style.configure("TButton", padding=4)
        self.style.configure("TLabel", font=("Microsoft YaHei UI", 10))
        self.style.configure("TEntry", font=("Microsoft YaHei UI", 10))

        # 数据
        self.file_list = []  # [(local_path, filename, size), ...]
        self.upload_thread: threading.Thread | None = None
        self._stop_flag = False

        self._build_ui()
        self._load_config()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        # 顶部服务器配置区
        config_frame = ttk.LabelFrame(self.root, text="服务器配置", padding=(10, 8))
        config_frame.pack(fill="x", padx=10, pady=(10, 5))

        ttk.Label(config_frame, text="服务器 IP:").grid(row=0, column=0, sticky="w", padx=(0, 5), pady=4)
        self.entry_host = ttk.Entry(config_frame, width=18)
        self.entry_host.grid(row=0, column=1, sticky="ew", padx=(0, 15), pady=4)

        ttk.Label(config_frame, text="用户名:").grid(row=0, column=2, sticky="w", padx=(0, 5), pady=4)
        self.entry_user = ttk.Entry(config_frame, width=14)
        self.entry_user.grid(row=0, column=3, sticky="ew", padx=(0, 15), pady=4)

        ttk.Label(config_frame, text="密码:").grid(row=1, column=0, sticky="w", padx=(0, 5), pady=4)
        self.entry_pass = ttk.Entry(config_frame, width=18, show="*")
        self.entry_pass.grid(row=1, column=1, sticky="ew", padx=(0, 15), pady=4)

        ttk.Label(config_frame, text="远程路径:").grid(row=1, column=2, sticky="w", padx=(0, 5), pady=4)
        self.entry_remote = ttk.Entry(config_frame, width=20)
        self.entry_remote.grid(row=1, column=3, sticky="ew", padx=(0, 15), pady=4)

        config_frame.columnconfigure(1, weight=1)
        config_frame.columnconfigure(3, weight=1)

        # 中部文件列表区
        file_frame = ttk.LabelFrame(self.root, text="待上传文件", padding=(10, 8))
        file_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # 工具栏
        toolbar = ttk.Frame(file_frame)
        toolbar.pack(fill="x", pady=(0, 6))

        self.btn_add = ttk.Button(toolbar, text="➕ 添加文件", command=self._on_add_files)
        self.btn_add.pack(side="left", padx=(0, 6))

        self.btn_remove = ttk.Button(toolbar, text="➖ 移除选中", command=self._on_remove_selected)
        self.btn_remove.pack(side="left", padx=(0, 6))

        self.btn_clear = ttk.Button(toolbar, text="🗑 清空列表", command=self._on_clear_list)
        self.btn_clear.pack(side="left", padx=(0, 6))

        self.lbl_file_summary = ttk.Label(toolbar, text="共 0 个文件，总计 0 B")
        self.lbl_file_summary.pack(side="right")

        # 列表 + 滚动条
        list_container = ttk.Frame(file_frame)
        list_container.pack(fill="both", expand=True)

        self.listbox = tk.Listbox(
            list_container,
            font=("Microsoft YaHei UI", 10),
            selectmode="extended",
            activestyle="none",
        )
        self.listbox.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=self.listbox.yview)
        scrollbar.pack(side="right", fill="y")
        self.listbox.config(yscrollcommand=scrollbar.set)

        # 底部上传控制区
        ctrl_frame = ttk.Frame(self.root, padding=(10, 6))
        ctrl_frame.pack(fill="x", padx=10, pady=(0, 5))

        self.btn_upload = ttk.Button(ctrl_frame, text="▶ 开始上传", command=self._on_start_upload)
        self.btn_upload.pack(side="left", padx=(0, 8))

        self.btn_cancel = ttk.Button(ctrl_frame, text="⏹ 取消上传", command=self._on_cancel_upload, state="disabled")
        self.btn_cancel.pack(side="left", padx=(0, 8))

        # 进度信息
        prog_frame = ttk.Frame(self.root, padding=(10, 0))
        prog_frame.pack(fill="x", padx=10, pady=(0, 5))

        self.lbl_current = ttk.Label(prog_frame, text="准备就绪", font=("Microsoft YaHei UI", 10, "bold"))
        self.lbl_current.pack(anchor="w")

        self.progress = ttk.Progressbar(prog_frame, orient="horizontal", mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(4, 4))

        self.lbl_progress = ttk.Label(prog_frame, text="0%  |  0 B / 0 B  |  0 B/s")
        self.lbl_progress.pack(anchor="w")

        # 日志区
        log_frame = ttk.LabelFrame(self.root, text="日志", padding=(6, 6))
        log_frame.pack(fill="both", expand=False, padx=10, pady=(0, 10))

        self.txt_log = tk.Text(
            log_frame,
            height=8,
            font=("Consolas", 9),
            wrap="word",
            state="disabled",
            bg="#f8f8f8",
        )
        self.txt_log.pack(side="left", fill="both", expand=True)

        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.txt_log.yview)
        log_scroll.pack(side="right", fill="y")
        self.txt_log.config(yscrollcommand=log_scroll.set)

    # ---------- 配置读写 ----------
    def _load_config(self):
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            self.entry_host.delete(0, tk.END)
            self.entry_host.insert(0, cfg.get("host", ""))
            self.entry_user.delete(0, tk.END)
            self.entry_user.insert(0, cfg.get("user", ""))
            self.entry_remote.delete(0, tk.END)
            self.entry_remote.insert(0, cfg.get("remote", ""))
            # 密码不保存，留空
        except Exception:
            pass

    def _save_config(self):
        cfg = {
            "host": self.entry_host.get().strip(),
            "user": self.entry_user.get().strip(),
            "remote": self.entry_remote.get().strip(),
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ---------- 日志 ----------
    def _log(self, msg: str):
        timestamp = time.strftime("%H:%M:%S")
        self.txt_log.config(state="normal")
        self.txt_log.insert(tk.END, f"[{timestamp}] {msg}\n")
        self.txt_log.see(tk.END)
        self.txt_log.config(state="disabled")

    # ---------- 文件列表操作 ----------
    def _on_add_files(self):
        paths = filedialog.askopenfilenames(title="选择要上传的文件")
        if not paths:
            return
        added = 0
        for p in paths:
            p = os.path.normpath(p)
            if any(item[0] == p for item in self.file_list):
                continue
            size = os.path.getsize(p)
            self.file_list.append((p, os.path.basename(p), size))
            self.listbox.insert(tk.END, f"{os.path.basename(p)}  ({format_size(size)})")
            added += 1
        self._update_summary()
        if added:
            self._log(f"已添加 {added} 个文件")

    def _on_remove_selected(self):
        selection = list(self.listbox.curselection())
        if not selection:
            return
        # 倒序删除避免索引变化
        for idx in sorted(selection, reverse=True):
            self.listbox.delete(idx)
            self.file_list.pop(idx)
        self._update_summary()
        self._log(f"已移除 {len(selection)} 个文件")

    def _on_clear_list(self):
        if not self.file_list:
            return
        if messagebox.askyesno("确认", "确定清空所有待上传文件？"):
            self.listbox.delete(0, tk.END)
            self.file_list.clear()
            self._update_summary()
            self._log("已清空文件列表")

    def _update_summary(self):
        total = sum(s for _, _, s in self.file_list)
        self.lbl_file_summary.config(text=f"共 {len(self.file_list)} 个文件，总计 {format_size(total)}")

    # ---------- 上传控制 ----------
    def _on_start_upload(self):
        if not self.file_list:
            messagebox.showwarning("提示", "请先添加要上传的文件")
            return

        host = self.entry_host.get().strip()
        user = self.entry_user.get().strip()
        pwd = self.entry_pass.get().strip()
        remote = self.entry_remote.get().strip()

        if not host:
            messagebox.showwarning("提示", "请输入服务器 IP")
            return
        if not user:
            messagebox.showwarning("提示", "请输入用户名")
            return
        if not pwd:
            messagebox.showwarning("提示", "请输入密码")
            return
        if not remote:
            messagebox.showwarning("提示", "请输入远程路径")
            return

        self._save_config()
        self._set_ui_uploading(True)
        self._stop_flag = False
        self._log("开始连接服务器...")

        self.upload_thread = threading.Thread(
            target=self._upload_worker,
            args=(host, user, pwd, remote),
            daemon=True,
        )
        self.upload_thread.start()

    def _on_cancel_upload(self):
        self._stop_flag = True
        self._log("正在取消上传...")
        self.btn_cancel.config(state="disabled")

    def _set_ui_uploading(self, uploading: bool):
        state_upload = "disabled" if uploading else "normal"
        state_cancel = "normal" if uploading else "disabled"
        self.btn_add.config(state=state_upload)
        self.btn_remove.config(state=state_upload)
        self.btn_clear.config(state=state_upload)
        self.btn_upload.config(state=state_upload)
        self.btn_cancel.config(state=state_cancel)
        self.entry_host.config(state=state_upload)
        self.entry_user.config(state=state_upload)
        self.entry_pass.config(state=state_upload)
        self.entry_remote.config(state=state_upload)

    def _upload_worker(self, host: str, user: str, pwd: str, remote_dir: str):
        client = SftpClient()
        total_bytes = sum(s for _, _, s in self.file_list)
        uploaded_bytes = 0
        success_count = 0
        fail_count = 0
        start_time = time.time()

        def update_total_progress():
            pct = (uploaded_bytes / total_bytes * 100) if total_bytes else 0
            self.root.after(0, lambda: self.progress.config(value=pct))
            elapsed = time.time() - start_time
            avg_speed = uploaded_bytes / elapsed if elapsed > 0 else 0
            self.root.after(
                0,
                lambda: self.lbl_progress.config(
                    text=f"{pct:.1f}%  |  {format_size(uploaded_bytes)} / {format_size(total_bytes)}  |  {format_speed(avg_speed)}"
                ),
            )

        try:
            client.connect(host, user, pwd)
            self.root.after(0, lambda: self._log(f"连接成功: {host}"))
        except Exception as e:
            self.root.after(0, lambda: self._log(f"连接失败: {e}"))
            self.root.after(0, lambda: messagebox.showerror("连接失败", str(e)))
            self.root.after(0, lambda: self._set_ui_uploading(False))
            return

        for idx, (local_path, filename, size) in enumerate(self.file_list):
            if self._stop_flag:
                self.root.after(0, lambda: self._log("上传已取消"))
                break

            self.root.after(0, lambda f=filename: self.lbl_current.config(text=f"正在上传: {f}"))
            self.root.after(0, lambda f=filename: self._log(f"开始上传: {f}  ({format_size(size)})"))

            file_start = uploaded_bytes

            def make_progress_cb(fstart=file_start):
                def cb(sent, total, speed):
                    nonlocal uploaded_bytes
                    uploaded_bytes = fstart + sent
                    update_total_progress()
                return cb

            try:
                client.reset_cancel()
                ok = client.upload_file(local_path, remote_dir, progress_callback=make_progress_cb())
                if self._stop_flag:
                    self.root.after(0, lambda f=filename: self._log(f"已取消: {f}"))
                    break
                if ok:
                    success_count += 1
                    self.root.after(0, lambda f=filename: self._log(f"上传成功: {f}"))
                else:
                    fail_count += 1
                    self.root.after(0, lambda f=filename: self._log(f"上传失败: {f}"))
            except Exception as e:
                fail_count += 1
                self.root.after(0, lambda f=filename, err=e: self._log(f"上传失败: {f}  ({err})"))

        client.disconnect()
        elapsed = time.time() - start_time
        self.root.after(
            0,
            lambda: self.lbl_current.config(
                text=f"上传结束  成功 {success_count} 个，失败 {fail_count} 个，耗时 {elapsed:.1f}s"
            ),
        )
        self.root.after(0, lambda: self.progress.config(value=100 if not fail_count and success_count == len(self.file_list) else self.progress["value"]))
        self.root.after(0, lambda: self._set_ui_uploading(False))

        if fail_count == 0 and success_count > 0 and not self._stop_flag:
            self.root.after(0, lambda: messagebox.showinfo("完成", f"全部上传成功！共 {success_count} 个文件。"))


# ---------- 入口 ----------
def main():
    root = tk.Tk()
    app = SftpUploaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
