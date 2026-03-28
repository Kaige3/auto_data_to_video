import os
import sys
import sqlite3
from data_manager import DataManager
from safe_downloader import download_video
from asr_extractor import extract_audio, transcribe_audio

def download_and_extract(video_id):
    db = DataManager()
    
    # 1. 从数据库获取视频链接
    print(f"🔍 正在从数据库查询视频: {video_id}")
    with db._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT video_url, title FROM materials WHERE id = ?", (video_id,))
        row = cursor.fetchone()
        
    if not row:
        print(f"❌ 错误: 数据库中找不到 ID 为 {video_id} 的记录。请确认 fast_extract.py 是否已经成功抓取该视频？")
        return
        
    video_url = row['video_url']
    title = row['title']
    
    if not video_url:
        print(f"❌ 错误: 视频 '{title}' 没有有效的下载链接。")
        return
        
    print(f"✅ 找到记录: {title[:30]}...")
    
    # 获取预期的物理路径
    video_path = db.get_video_path(video_id)
    audio_path = db.get_audio_path(video_id)
    
    # 2. 检查并下载视频
    if not os.path.exists(video_path) or os.path.getsize(video_path) == 0:
        print(f"⬇️ 本地未找到视频，开始下载...")
        success = download_video(video_url, video_path)
        if not success:
            print("❌ 下载视频失败，停止提取。")
            return
        print(f"✅ 下载完成: {video_path}")
        # 更新状态为已下载
        db.update_task_status(video_id, 1)
    else:
        print(f"⏭️ 视频已存在本地，跳过下载。")
        
    print("\n" + "-"*30)
    print("🧠 开始提取视频文案...")
    
    # 3. 提取音频
    if not extract_audio(video_path, audio_path):
        print("❌ 音频提取失败")
        return
        
    # 4. 语音转文字
    text = transcribe_audio(audio_path)
    
    # 5. 清理音频缓存
    if os.path.exists(audio_path):
        os.remove(audio_path)
        print("🧹 已清理临时音频缓存文件。")
        
    if text:
        # 将文案保存到数据库中
        try:
            db.save_content_result(video_id, 'raw_text', text.strip())
            db.update_task_status(video_id, 2)
            print("💾 文案已存入数据库 (状态: 2-ASR完)")
        except Exception as e:
            print(f"⚠️ 存入数据库时发生错误: {e}")
            
        print("\n" + "="*50)
        print(f"📝 最终提取文案结果 ({title[:20]}...)：")
        print("="*50)
        print(text.strip())
        print("="*50)
    else:
        print("⚠️ 未能提取出任何文案内容。")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        vid = sys.argv[1]
    else:
        vid = "fc794da65079fc9a8489dfd6ee2851b5"
        
    download_and_extract(vid)
