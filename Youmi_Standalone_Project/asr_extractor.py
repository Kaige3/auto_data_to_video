import os
import time
import warnings
from pathlib import Path
from data_manager import DataManager

# 初始化 DataManager
db = DataManager()

# 忽略 Whisper 内部的 FP16 警告
warnings.filterwarnings("ignore", message="FP16 is not supported on CPU; using FP32 instead")

def extract_audio(video_path, audio_path):
    """使用 ffmpeg-python 提取音频（更轻量）"""
    import ffmpeg
    try:
        print(f"🎵 正在从视频提取音频...")
        stream = ffmpeg.input(video_path)
        stream = ffmpeg.output(stream, audio_path, acodec='pcm_s16le', ac=1, ar='16k', loglevel='quiet')
        ffmpeg.run(stream, overwrite_output=True)
        return True
    except ffmpeg.Error as e:
        print(f"❌ 提取音频失败，请确保系统已安装 ffmpeg: {e}")
        return False
    except ImportError:
        print(f"❌ 请先安装 ffmpeg-python: uv pip install ffmpeg-python")
        return False

def transcribe_audio(audio_path):
    """使用 Whisper 模型将音频转为文字"""
    try:
        import whisper
    except ImportError:
        print("❌ 请先安装 whisper: uv pip install openai-whisper")
        return None

    try:
        # 使用 base 模型，兼顾速度和准确率。如果需要更高准确率可换为 'small' 或 'medium'
        print("🧠 正在加载 Whisper 模型...")
        model = whisper.load_model("base")
        
        print("✍️ 正在识别语音，这可能需要一点时间...")
        start_time = time.time()
        result = model.transcribe(audio_path, language="zh") # 强制指定中文提升速度
        end_time = time.time()
        
        print(f"⏱️ 识别完成！耗时: {end_time - start_time:.2f} 秒")
        return result["text"]
    except Exception as e:
        print(f"❌ 识别失败: {e}")
        return None

def main():
    print("🎙️ 启动【大脑】后台服务 (自动轮询视频提取文案)...")
    
    while True:
        try:
            # 从数据库获取待 ASR 的任务
            pending_tasks = db.get_pending_tasks("asr", limit=5)
            
            if not pending_tasks:
                # print("⏳ 当前没有待进行 ASR 识别的视频任务，等待中...")
                time.sleep(10)
                continue
                
            print(f"\n📦 找到 {len(pending_tasks)} 个视频任务待处理。")
            
            for task in pending_tasks:
                material_id = task['id']
                video_title = task['title']
                
                print(f"\n🎬 目标视频: {video_title[:30]}...")
                
                # 1. 使用 DataManager 直接获取准确的物理路径
                target_video = db.get_video_path(material_id)
                audio_path = db.get_audio_path(material_id)
                
                if not os.path.exists(target_video):
                    print(f"⚠️ 未找到视频文件 ({target_video})，可能已被删除，标记为失败。")
                    db.update_task_status(material_id, -1) # 标记为失败
                    continue
                    
                # 2. 提取音频到专门的 cache 目录
                if not extract_audio(target_video, audio_path):
                    db.update_task_status(material_id, -1)
                    continue
                    
                # 3. 语音转文字
                text = transcribe_audio(audio_path)
                
                # 4. 保存和清理
                if text:
                    # 将文案保存到数据库中
                    db.save_content_result(material_id, 'raw_text', text.strip())
                    # 更新状态为已完成 ASR (待 LLM)
                    db.update_task_status(material_id, 2) 
                    
                    print(f"\n✅ 文案提取成功，已保存至数据库！")
                    print("-" * 50)
                    print(text.strip()[:100] + "..." if len(text) > 100 else text.strip())
                    print("-" * 50)
                else:
                    print("\n⚠️ 提取到的文案为空。")
                    db.update_task_status(material_id, -1)
                    
                # 视需求决定是否保留 audio_cache。目前选择用完即删，节省空间。
                if os.path.exists(audio_path):
                    os.remove(audio_path)
                    print("🧹 已清理临时音频缓存文件。")
                    
            print("✅ 本批次 ASR 任务执行完毕，继续轮询...")
            
        except Exception as e:
            print(f"⚠️ 大脑提取器发生异常: {e}，休息10秒后重试。")
            time.sleep(10)

if __name__ == "__main__":
    main()
