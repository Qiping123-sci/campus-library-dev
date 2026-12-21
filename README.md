# 校园图书借阅管理系统

山邮书房提供馆藏检索、借阅、续借与归还功能。演示时请使用虚构用户名和独立密码。

## 本地运行
使用 Python 3.13，执行 python -m pip install -r requirements.txt 安装依赖，再运行 python app.py，访问 http://127.0.0.1:8765/ 。

注册后检索《算法图解》，完成借阅、续借、归还。馆员由维护者在本机运行 python librarian.py 指定，普通注册只获得读者权限。

本项目由 AI 辅助开发，供课程实践与验证。

## 演示与验证
[在线演示](https://campus-library-dev-jdvi.onrender.com/) · [系统设计](docs/系统设计说明.md) · [开发记录](docs/开发记录.md)

本地运行 python test_flow.py 验证借阅规则。云端使用 Render 免费 Web 服务和 PostgreSQL。免费服务空闲后可能需要等待唤醒，免费数据库有效期为 30 天，请勿存放真实数据。
