# 🇻🇳 Vietnam News Telegram Bot

Bot tự động lấy tin tức về Việt Nam từ thế giới và gửi lên Telegram 2 lần/ngày.

## ✨ Tính năng

| Tính năng | Chi tiết |
|-----------|---------|
| **Nguồn tin** | Google News RSS · NewsAPI · Reuters · BBC · AP News |
| **Lọc thông minh** | Chỉ lấy bài liên quan Việt Nam, loại bỏ trùng lặp |
| **Emoji chủ đề** | 🏛️ Chính trị · 💰 Kinh tế · ⚔️ Quốc phòng · 🌏 Du lịch · ... |
| **Lịch gửi** | 🌅 7:00 sáng và 🌆 17:00 chiều mỗi ngày |
| **Lưu trữ** | SQLite – không gửi lại bài đã gửi |
| **Log** | Ghi ra console + file `bot.log` |

## 🚀 Cài đặt nhanh

### 1. Clone / tải code

```bash
git clone <repo> vietnam_news_bot
cd vietnam_news_bot
```

### 2. Cài thư viện

```bash
pip install -r requirements.txt
```

### 3. Tạo Telegram Bot

1. Mở Telegram → nhắn tin `@BotFather`
2. Gõ `/newbot` → đặt tên → lấy **Token**
3. Thêm bot vào kênh/nhóm với quyền **Post Messages**
4. Lấy Chat ID:
   - Kênh public: dùng `@ten_kenh`
   - Kênh private/nhóm: dùng `@userinfobot` hoặc API `getUpdates`

### 4. Cấu hình

```bash
cp .env.example .env
# Mở .env và điền TELEGRAM_TOKEN và TELEGRAM_CHAT_ID
```

### 5. Chạy bot

```bash
# Chạy trực tiếp
python bot.py

# Hoặc dùng python-dotenv (tự động đọc .env)
pip install python-dotenv
# Thêm 2 dòng đầu bot.py:
# from dotenv import load_dotenv
# load_dotenv()
python bot.py
```

## ☁️ Chạy 24/7 trên server

### Option A: systemd (Linux VPS)

```bash
sudo nano /etc/systemd/system/vnnewsbot.service
```

```ini
[Unit]
Description=Vietnam News Telegram Bot
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/vietnam_news_bot
EnvironmentFile=/home/ubuntu/vietnam_news_bot/.env
ExecStart=/usr/bin/python3 bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable vnnewsbot
sudo systemctl start vnnewsbot
sudo systemctl status vnnewsbot
```

### Option B: PM2 (Node process manager)

```bash
pip install pm2  # hoặc npm install -g pm2
pm2 start bot.py --name vnnewsbot --interpreter python3
pm2 save && pm2 startup
```

### Option C: Docker

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["python", "bot.py"]
```

```bash
docker build -t vnnewsbot .
docker run -d --env-file .env --name vnnewsbot vnnewsbot
```

## 📡 Nguồn tin

| Nguồn | Miễn phí | Cần key | Ghi chú |
|-------|----------|---------|---------|
| Google News RSS | ✅ | ❌ | Ổn định, đa ngôn ngữ |
| NewsAPI | ✅* | ✅ | 100 req/ngày (free tier) |
| Reuters | ✅ | ❌ | Scraping trực tiếp |
| BBC News | ✅ | ❌ | Scraping trực tiếp |
| AP News | ✅ | ❌ | Scraping trực tiếp |

*NewsAPI free tier: 100 request/ngày, chỉ lấy tin trong 30 ngày

## 🛠️ Tuỳ chỉnh

**Thay đổi giờ gửi** – sửa trong `bot.py`:
```python
SEND_TIMES = ["07:00", "17:00"]
```

**Thêm nguồn scraping** – thêm vào `SCRAPE_SOURCES`:
```python
{
    "name":     "Al Jazeera",
    "url":      "https://www.aljazeera.com/tag/vietnam/",
    "selector": "a.article-card__title-link",
    "base_url": "https://www.aljazeera.com",
},
```

**Thêm keyword lọc** – sửa `VIETNAM_KEYWORDS`:
```python
VIETNAM_KEYWORDS = ["vietnam", "viet nam", "việt nam", "hanoi", "hcmc", ...]
```

**Thêm chủ đề emoji** – thêm vào `CATEGORIES`:
```python
"education|university|student|scholarship": "🎓",
```

## 📊 Ví dụ tin nhắn Telegram

```
🌐 Vietnam News Digest – 🌅 Bản tin sáng 15/01/2025 07:00
────────────────────────────────

💰 Vietnam's GDP grows 7.1% in 2024, beating targets
Driven by strong manufacturing exports and FDI inflows...
📰 Reuters  |  Đọc thêm →

─────────────────
🏛️ US and Vietnam strengthen diplomatic ties
Both nations signed agreements covering trade and defence...
📰 BBC News  |  Đọc thêm →
```

## 🐛 Xử lý lỗi thường gặp

| Lỗi | Nguyên nhân | Giải pháp |
|-----|-------------|-----------|
| `Unauthorized` | Token sai | Kiểm tra `TELEGRAM_TOKEN` |
| `Chat not found` | Chat ID sai | Đảm bảo bot đã join kênh/nhóm |
| `Forbidden` | Bot không có quyền gửi | Gán quyền Admin cho bot |
| Không lấy được BBC | IP bị chặn | Dùng proxy hoặc VPS nước ngoài |
