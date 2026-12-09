# 学习任务与资料管理系统

在自己的电脑上，用浏览器按课程整理作业、截止日期、网页资料和笔记。首页显示待完成事项及任务完成率。应用使用 Python 3.12、Flask、SQLite 和 Waitress，所有页面资源随源码提供。

[项目技术总结](https://yiwen-youart.github.io/study-task-notebook/)

## 启动

先解压整个源码目录。首次准备需要安装 Python 3.12 和联网下载依赖。macOS 用户可以双击同目录的「启动学习手记.command」，看到本机访问地址后，用浏览器打开它。双击启动时会检查默认端口是否可用，遇到占用会选择其他端口。学校电脑如限制双击脚本，可以按以下步骤手动运行。

在源码文件夹中打开终端，Windows 使用 PowerShell。每条命令执行结束后再执行下一条。

macOS：

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Windows：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

在浏览器打开 http://127.0.0.1:5000 。端口已被占用时，在启动命令的 `run.py` 后加 `--port 5050`，再打开 http://127.0.0.1:5050 。使用过程中保持终端窗口打开。按 Ctrl+C 停止，再次使用只需执行最后一条启动命令。准备好依赖后可离线使用，打开外部资料网页需要相应网络。

## 第一份实验报告

1. 在「课程管理」新增「植物生理学实验」，学期填「2026-2027-1」。
2. 在「学习任务」为这门课新建「完成叶绿素测定报告」，截止日期选今天，优先级选高。
3. 在任务详情点「添加资料」，选文字笔记，写下「比较三组样本的吸光度」。保存后从资料详情点任务名返回。
4. 先改为进行中，再改为已完成。到「学习概览」选这门课程，唯一任务完成时完成率为 100.0%。
5. 把状态改回进行中，再看概览。完成率变为 0.0%，任务重新出现在即将到期列表。
6. 在练习数据中删除任务，到「学习资料」确认笔记仍在，关联任务已清空。

## 数据和备份

业务数据保存在源码目录下的 `instance/study.db`。在终端按 Ctrl+C 停止程序后，复制此文件到其他目录即为备份。要恢复时先停止程序，另存当前数据库，再放入备份文件并启动。若数据库结构不兼容，请检查选择的数据目录。会话密钥和错误日志也位于 instance 中。用 `--data-dir` 可为课堂演示指定独立目录。

## 读代码

| 文件 | 可以从这里解释的问题 |
| --- | --- |
| run.py、app/__init__.py | 浏览器如何连到本机服务，单次请求如何取得与释放数据库连接 |
| app/web.py | 表单由谁接收，为什么保存成功后浏览器跳转到详情页 |
| app/services.py | 哪些任务算逾期，资料为何只能关联同一课程的任务 |
| app/repository.py | 筛选条件如何组合，统计数字从哪里来 |
| app/models.py、app/schema.sql | 课程、任务和资料的关系，删除任务时为什么笔记保留 |
| app/db.py | 一次操作中部分写入失败时，为什么之前的修改可以撤销 |
| app/templates、app/static | 页面如何展示数据，课程筛选如何改变可选关联任务 |

## 复核测试

在已安装依赖的源码目录中运行以下命令。macOS 可将 `python` 换成 `.venv/bin/python`，Windows 可换成 `.\.venv\Scripts\python.exe`。

```sh
python -m unittest discover -s tests -v
python -m tests.benchmark
```

测试使用临时数据库。性能脚本生成 100 门课程、1,000 项任务和 1,000 条资料，在本机 HTTP 服务上预热后分别测量四类操作，每类输出 20 次中的最长响应时间和达标次数。
