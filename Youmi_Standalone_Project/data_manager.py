import sqlite3
import json
from datetime import datetime
import os

class DataManager:
    def __init__(self, db_path="data/youmi_data.db"):
        # 1. 基础目录设置
        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.data_dir = os.path.join(self.base_dir, "data")
        
        # 2. 资源目录设置
        self.raw_videos_dir = os.path.join(self.data_dir, "raw_videos")
        self.audio_cache_dir = os.path.join(self.data_dir, "audio_cache")
        
        # 确保所有目录存在
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        os.makedirs(self.raw_videos_dir, exist_ok=True)
        os.makedirs(self.audio_cache_dir, exist_ok=True)
        
        self.db_path = db_path
        self._init_db()

    def get_video_path(self, video_id):
        """根据 ID 获取本地预期的视频物理路径"""
        return os.path.join(self.raw_videos_dir, f"{video_id}.mp4")
        
    def get_audio_path(self, video_id):
        """根据 ID 获取本地预期的音频缓存物理路径"""
        return os.path.join(self.audio_cache_dir, f"{video_id}.wav")

    def _get_connection(self):
        # 启用外键支持并返回字典形式的行
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self):
        """初始化数据库表结构"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # 1. 核心视频主表 (Metadata & Latest State)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS materials (
                    id TEXT PRIMARY KEY,
                    title TEXT,
                    video_url TEXT,
                    share_url TEXT,
                    duration INTEGER,
                    cover_url TEXT,
                    status INTEGER DEFAULT 0,
                    account_tag TEXT,
                    created_at DATETIME
                )
            ''')
            
            # 2. 指标流水表 (Dynamic Metrics)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS material_metrics (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    material_id TEXT,
                    impression INTEGER,
                    like_count INTEGER,
                    comment_count INTEGER,
                    favorite_count INTEGER,
                    share_count INTEGER,
                    recorded_at DATETIME,
                    FOREIGN KEY(material_id) REFERENCES materials(id) ON DELETE CASCADE
                )
            ''')
            
            # 3. 文本加工表 (Processing Results)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS material_contents (
                    material_id TEXT PRIMARY KEY,
                    raw_text TEXT,
                    ai_rewrite TEXT,
                    keywords TEXT,
                    FOREIGN KEY(material_id) REFERENCES materials(id) ON DELETE CASCADE
                )
            ''')
            
            # 创建索引以加速查询
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_materials_status ON materials(status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_metrics_material_id ON material_metrics(material_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_metrics_recorded_at ON material_metrics(recorded_at)')
            
            conn.commit()

    def save_raw_intercept(self, data):
        """脚本B截获数据时调用"""
        material_id = data.get('id')
        if not material_id:
            return False
            
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # 1. UPSERT (更新或插入) 主表
            cursor.execute("SELECT id, video_url, status FROM materials WHERE id = ?", (material_id,))
            row = cursor.fetchone()
            
            if row:
                old_video_url = row['video_url']
                old_status = row['status']
                new_video_url = data.get('video_url', old_video_url)
                
                # 检查 status，如果 URL 更新了且之前失败了，重置 status 为 0
                new_status = old_status
                if old_video_url != new_video_url and old_status in (-1, 0): 
                    new_status = 0
                    
                cursor.execute('''
                    UPDATE materials 
                    SET title = COALESCE(?, title),
                        video_url = ?,
                        share_url = COALESCE(?, share_url),
                        duration = COALESCE(?, duration),
                        cover_url = COALESCE(?, cover_url),
                        status = ?,
                        account_tag = COALESCE(?, account_tag)
                    WHERE id = ?
                ''', (
                    data.get('title'),
                    new_video_url,
                    data.get('share_url'),
                    data.get('duration'),
                    data.get('cover_url'),
                    new_status,
                    data.get('account_tag'),
                    material_id
                ))
            else:
                cursor.execute('''
                    INSERT INTO materials (id, title, video_url, share_url, duration, cover_url, status, account_tag, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
                ''', (
                    material_id,
                    data.get('title'),
                    data.get('video_url'),
                    data.get('share_url'),
                    data.get('duration'),
                    data.get('cover_url'),
                    data.get('account_tag'),
                    now
                ))
                
            # 2. 如果指标有变化，INSERT 流水表
            cursor.execute('''
                SELECT impression, like_count, comment_count, favorite_count, share_count 
                FROM material_metrics 
                WHERE material_id = ? 
                ORDER BY recorded_at DESC LIMIT 1
            ''', (material_id,))
            
            last_metric = cursor.fetchone()
            new_metric = (
                data.get('impression', 0),
                data.get('like_count', 0),
                data.get('comment_count', 0),
                data.get('favorite_count', 0),
                data.get('share_count', 0)
            )
            
            should_insert_metric = True
            if last_metric:
                old_metric = (
                    last_metric['impression'], last_metric['like_count'], 
                    last_metric['comment_count'], last_metric['favorite_count'], 
                    last_metric['share_count']
                )
                if old_metric == new_metric:
                    should_insert_metric = False
            
            if should_insert_metric:
                cursor.execute('''
                    INSERT INTO material_metrics (material_id, impression, like_count, comment_count, favorite_count, share_count, recorded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    material_id,
                    new_metric[0], new_metric[1], new_metric[2], new_metric[3], new_metric[4],
                    now
                ))
                
            conn.commit()
            return True

    def get_pending_tasks(self, task_type="download", limit=10):
        """Worker 脚本拿活儿时调用"""
        # TaskType 对应不同的 status 过滤
        # 0:待下载, 1:已下载(待ASR), 2:ASR完(待LLM), 3:LLM完(待同步), 4:已同步
        status_map = {
            "download": 0,
            "asr": 1,
            "llm": 2,
            "sync": 3
        }
        
        target_status = status_map.get(task_type)
        if target_status is None:
            raise ValueError(f"Unknown task_type: {task_type}")
            
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM materials 
                WHERE status = ? 
                ORDER BY created_at ASC 
                LIMIT ?
            ''', (target_status, limit))
            
            return [dict(row) for row in cursor.fetchall()]

    def update_task_status(self, material_id, new_status):
        """更新主表状态"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE materials SET status = ? WHERE id = ?', (new_status, material_id))
            conn.commit()

    def save_content_result(self, material_id, content_type, content_data):
        """专门存耗时加工的结果（ASR 和 LLM）"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT material_id FROM material_contents WHERE material_id = ?', (material_id,))
            exists = cursor.fetchone()
            
            if not exists:
                cursor.execute('INSERT INTO material_contents (material_id) VALUES (?)', (material_id,))
                
            if content_type == 'raw_text':
                cursor.execute('UPDATE material_contents SET raw_text = ? WHERE material_id = ?', (content_data, material_id))
            elif content_type == 'ai_rewrite':
                if isinstance(content_data, (dict, list)):
                    content_data = json.dumps(content_data, ensure_ascii=False)
                cursor.execute('UPDATE material_contents SET ai_rewrite = ? WHERE material_id = ?', (content_data, material_id))
            elif content_type == 'keywords':
                cursor.execute('UPDATE material_contents SET keywords = ? WHERE material_id = ?', (content_data, material_id))
                
            conn.commit()

    def sync_to_feishu(self, material_id):
        """同步飞书逻辑"""
        # 聚合 materials + metrics + contents 三张表的数据，拼成一个大 JSON 推送
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # 1. 获取元数据
            cursor.execute('SELECT * FROM materials WHERE id = ?', (material_id,))
            material = cursor.fetchone()
            if not material:
                return False
            material_dict = dict(material)
            
            # 2. 获取最新指标快照
            cursor.execute('''
                SELECT impression, like_count, comment_count, favorite_count, share_count, recorded_at
                FROM material_metrics 
                WHERE material_id = ? 
                ORDER BY recorded_at DESC LIMIT 1
            ''', (material_id,))
            latest_metric = cursor.fetchone()
            if latest_metric:
                material_dict.update(dict(latest_metric))
                
            # 计算 24 小时爆发力 (最新点赞 - 24小时前点赞 = 日增量)
            cursor.execute('''
                SELECT like_count
                FROM material_metrics 
                WHERE material_id = ? AND recorded_at <= datetime('now', '-1 day')
                ORDER BY recorded_at DESC LIMIT 1
            ''', (material_id,))
            yesterday_metric = cursor.fetchone()
            if latest_metric and yesterday_metric:
                material_dict['like_increase_24h'] = latest_metric['like_count'] - yesterday_metric['like_count']
            else:
                material_dict['like_increase_24h'] = 0
                
            # 3. 获取文本加工结果
            cursor.execute('SELECT * FROM material_contents WHERE material_id = ?', (material_id,))
            content = cursor.fetchone()
            if content:
                content_dict = dict(content)
                if content_dict.get('ai_rewrite'):
                    try:
                        content_dict['ai_rewrite'] = json.loads(content_dict['ai_rewrite'])
                    except:
                        pass
                material_dict['contents'] = content_dict
            
            # 4. 推送逻辑 (TODO: 飞书 API)
            print("🚀 推送数据至飞书多维表格:")
            print(json.dumps(material_dict, ensure_ascii=False, indent=2))
            
            # 标记为已同步
            self.update_task_status(material_id, 4)
            return True

# 简单测试代码
if __name__ == "__main__":
    db = DataManager("data/test_youmi_data.db")
    
    # 模拟脚本B截获数据
    sample_data = {
        "id": "fc794da_test_001",
        "title": "如何在一周内涨粉十万",
        "video_url": "http://example.com/video123.mp4",
        "duration": 60,
        "impression": 50000,
        "like_count": 2000
    }
    
    db.save_raw_intercept(sample_data)
    print("✅ 数据已保存至核心表与流水表")
    
    # 模拟Worker拿活
    tasks = db.get_pending_tasks("download")
    print(f"📦 待下载任务数: {len(tasks)}")
    
    # 模拟同步飞书
    db.sync_to_feishu("fc794da_test_001")
