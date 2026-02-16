import tkinter as tk
from tkinter import messagebox
import multiprocessing as mp
import queue
import time
import sys

# 子进程工作函数
def worker(in_queue, out_queue, pause_flag):
    """
    从 in_queue 获取参数，处理后把结果放入 out_queue。
    如果获取到 None 则退出循环。
    通过 pause_flag 控制暂停（pause_flag.value == 1 时暂停）。
    """
    while True:
        # 检查暂停标志：若暂停则循环等待，每隔0.1秒检查一次
        while pause_flag.value == 1:
            time.sleep(0.1)

        try:
            # 从输入队列获取参数，超时0.5秒以便能够响应暂停
            param = in_queue.get(timeout=0.5)
        except queue.Empty:
            # 超时说明队列暂时为空，继续循环（可能后续有数据或 None）
            continue

        # 遇到哨兵 None，结束进程
        if param is None:
            break

        # 模拟处理任务（计算平方），耗时0.2秒
        result = param * param
        time.sleep(0.5)

        # 将结果放入输出队列（主进程仅用于计数，这里放入任意值）
        out_queue.put(result)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("多进程进度示例")
        self.geometry("300x150")

        # 任务参数：0~49 共50个数字
        self.total_tasks = 50
        self.tasks_done = 0

        # 子进程相关变量
        self.processes = []
        self.pause_flag = None
        self.in_queue = None
        self.out_queue = None

        # 界面元素
        self.label_info = tk.Label(self, text="点击“开始”处理任务")
        self.label_info.pack(pady=10)

        self.progress_label = tk.Label(self, text="已完成: 0 / {}".format(self.total_tasks))
        self.progress_label.pack()

        self.btn_start = tk.Button(self, text="开始处理", command=self.start_processing)
        self.btn_start.pack(pady=5)

        self.btn_pause = tk.Button(self, text="暂停", command=self.toggle_pause, state=tk.DISABLED)
        self.btn_pause.pack(pady=5)

        # 窗口关闭时尝试终止子进程
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def start_processing(self):
        """启动子进程，准备队列并放入任务参数"""
        # 禁用开始按钮，启用暂停按钮
        self.btn_start.config(state=tk.DISABLED)
        self.btn_pause.config(state=tk.NORMAL, text="暂停")

        # 重置计数
        self.tasks_done = 0
        self.progress_label.config(text="已完成: 0 / {}".format(self.total_tasks))

        # 创建跨进程队列和共享标志
        self.in_queue = mp.Queue()
        self.out_queue = mp.Queue()
        self.pause_flag = mp.Value('b', 0)  # 0: 运行, 1: 暂停

        # 放入任务参数（0 ~ total_tasks-1）
        for i in range(self.total_tasks):
            self.in_queue.put(i)

        # 放入与子进程数量相等的哨兵 None，每个子进程取到 None 后退出
        num_processes = mp.cpu_count()  # 使用CPU核心数作为进程数
        for _ in range(num_processes):
            self.in_queue.put(None)

        # 创建并启动子进程
        self.processes = []
        for _ in range(num_processes):
            p = mp.Process(
                target=worker,
                args=(self.in_queue, self.out_queue, self.pause_flag)
            )
            p.daemon = True  # 主进程退出时子进程自动终止
            p.start()
            self.processes.append(p)

        # 开始定期轮询输出队列
        self.poll_output_queue()

    def poll_output_queue(self):
        """每隔100ms检查 out_queue 中是否有新结果，更新界面"""
        try:
            # 非阻塞获取所有可用结果（只计数）
            while True:
                result = self.out_queue.get_nowait()
                self.tasks_done += 1
                self.progress_label.config(
                    text="已完成: {} / {}".format(self.tasks_done, self.total_tasks)
                )
        except queue.Empty:
            pass

        # 检查是否所有任务已完成
        if self.tasks_done >= self.total_tasks:
            self.progress_label.config(text="所有任务完成！")
            self.btn_pause.config(state=tk.DISABLED)
            self.btn_start.config(state=tk.NORMAL)
            # 可以在这里做清理（如等待子进程自然结束，但因为是daemon，退出主进程时会自动终止）
        else:
            # 未完成则继续轮询
            self.after(100, self.poll_output_queue)

    def toggle_pause(self):
        """切换暂停/继续状态"""
        if self.pause_flag is None:
            return
        if self.pause_flag.value == 0:
            self.pause_flag.value = 1
            self.btn_pause.config(text="继续")
        else:
            self.pause_flag.value = 0
            self.btn_pause.config(text="暂停")

    def on_closing(self):
        """窗口关闭时尝试终止所有子进程"""
        if self.processes:
            for p in self.processes:
                if p.is_alive():
                    p.terminate()   # 强制终止
                    p.join(timeout=1)
        self.destroy()


if __name__ == "__main__":
    # Windows 下必须将启动代码放在该判断内
    mp.freeze_support()   # 防止打包成exe时出现递归问题
    app = App()
    app.mainloop()