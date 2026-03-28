import os
import time
import random
import requests
from tqdm import tqdm  # 用于显示进度条
from data_manager import DataManager

# 初始化 DataManager
db = DataManager()

def download_video(url, save_path):
    """
    使用流式下载视频文件，模拟真实用户的下载行为
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "video/webm,video/ogg,video/*;q=0.9,application/ogg;q=0.7,audio/*;q=0.6,*/*;q=0.5",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://console.youshu.youcloud.com/"
    }
    
    try:
        # 使用 stream=True 进行流式下载
        response = requests.get(url, headers=headers, stream=True, timeout=30)
        response.raise_for_status()
        
        # 获取文件总大小
        total_size = int(response.headers.get('content-length', 0))
        
        # 使用 tqdm 显示下载进度
        with open(save_path, 'wb') as file, tqdm(
            desc=os.path.basename(save_path),
            total=total_size,
            unit='iB',
            unit_scale=True,
            unit_divisor=1024,
        ) as bar:
            for data in response.iter_content(chunk_size=1024):
                size = file.write(data)
                bar.update(size)
                
        return True
    except Exception as e:
        print(f"❌ 下载失败: {e}")
        # 如果下载失败但文件已经创建，清理残缺文件
        if os.path.exists(save_path):
            os.remove(save_path)
        return False

def main():
    print("🛡️ 启动【搬运工】后台服务 (自动轮询下载视频)...")
    print(f"📁 视频将保存在: {db.raw_videos_dir}")
    
    while True:
        try:
            # 每次获取一批待下载任务
            videos_to_download = db.get_pending_tasks("download", limit=5)
            
            if not videos_to_download:
                # print(f"⏳ 当前没有待下载任务，等待中...")
                time.sleep(10) # 每10秒检查一次
                continue
                        
            print(f"\n📊 从数据库获取了 {len(videos_to_download)} 个待下载任务，开始执行...")
            
            for idx, video in enumerate(videos_to_download, 1):
                material_id = video['id']
                video_url = video['video_url']
                
                if not video_url:
                    print(f"⚠️ 视频 {video['title'][:30]}... 缺少下载链接，标记为失败。")
                    db.update_task_status(material_id, -1) # 标记为失败
                    continue
                    
                print(f"\n[{idx}/{len(videos_to_download)}] 准备下载: {video['title'][:30]}...")
                
                # 3. 使用 ID 命名法，从 DataManager 获取标准化路径
                save_path = db.get_video_path(material_id)
                
                # 检查是否已下载
                if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
                    print(f"⏭️ 文件已存在: {save_path}，标记为已下载")
                    db.update_task_status(material_id, 1) # 状态 1: 已下载(待ASR)
                    continue
                    
                # 4. 执行下载
                if download_video(video_url, save_path):
                    db.update_task_status(material_id, 1) # 状态 1: 已下载(待ASR)
                    print(f"✅ 下载成功，数据库状态已更新为: 已下载")
                else:
                    db.update_task_status(material_id, -1) # 标记为失败
                    print(f"❌ 下载失败，数据库状态已更新为: 失败 (-1)")
                    
                # 5. 【核心】稳定与低风险的睡眠机制
                sleep_time = random.uniform(3.0, 8.0)
                print(f"💤 模拟真人操作，随机休息 {sleep_time:.2f} 秒...")
                time.sleep(sleep_time)
                
            print("✅ 本批次任务执行完毕，继续轮询...")
            
        except Exception as e:
            print(f"⚠️ 搬运工发生异常: {e}，休息10秒后重试。")
            time.sleep(10)

if __name__ == "__main__":
    main()
