# 智就业平台 · 运行镜像
FROM python:3.11-slim

# 设置时区，避免日志时间差 8 小时
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

WORKDIR /app

# 先装依赖，利用镜像层缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 再拷贝代码
COPY backend ./backend
COPY frontend ./frontend
COPY database ./database
COPY scripts ./scripts
COPY data ./data

ENV APP_HOST=0.0.0.0
ENV APP_PORT=5000
ENV PYTHONUNBUFFERED=1

EXPOSE 5000

# 启动前等数据库就绪 → 建账号 → 导入数据（已存在则跳过） → 起服务
CMD ["sh", "-c", "python scripts/init_admin.py && python scripts/import_data.py && python backend/app.py"]
