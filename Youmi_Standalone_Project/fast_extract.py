import asyncio 
import json 
import os
import datetime
from playwright.async_api import async_playwright 
from data_manager import DataManager

# 初始化 DataManager
db = DataManager()

async def main(): 
    print("🚀 启动数据捕获网关 (等待 RPA 接管)...")
    async with async_playwright() as p: 
        # 1. 启动并复用 MediaCrawler 已经登录过的用户目录 
        user_data = os.path.join(os.getcwd(), "browser_data", "cdp_youmi_user_data_dir")
         
        # 启动一个带界面的浏览器，并暴露 CDP 调试端口给影刀
        context = await p.chromium.launch_persistent_context( 
            user_data_dir=user_data, 
            headless=False, 
        args=[
            '--disable-blink-features=AutomationControlled',
            '--remote-debugging-port=9222',
            # 🎯 核心解决参数：
            '--no-first-run',              # 跳过首次运行检查
            '--no-default-browser-check',  # 不检查默认浏览器
            '--disable-extensions-file-access-check', # 禁用插件文件访问检查
            '--enable-automation',         # 明确声明自动化，但配合stealth使用
        ],
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
            channel="chrome" # 使用系统安装的 Chrome
        ) 
         
        page = context.pages[0] if context.pages else await context.new_page() 
        
        # 隐藏 webdriver 痕迹
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            })
        """)
 
        # 2. 注入拦截逻辑：只监听那个 getKolGlobalMaterialList 或 getShopGlobalMaterialList
        async def handle_response(response):
            # 放宽过滤条件，有些请求可能不是严格的 POST，或者 URL 不仅仅是 graphql
            # 我们通过判断请求的 resource_type 是否为 fetch/xhr 或者检查 URL
            if "graphql" in response.url or "api.youshu.youcloud.com" in response.url:
                # 忽略预检请求 OPTIONS
                if response.request.method == "OPTIONS":
                    return
                    
                try:
                    req_payload = response.request.post_data
                    if not req_payload:
                        return
                        
                    # 打印一下载荷中的 operationName 帮助定位
                    try:
                        payload_json = json.loads(req_payload)
                        if isinstance(payload_json, dict) and 'operationName' in payload_json:
                            print(f"🔍 拦截到请求: {payload_json['operationName']}")
                    except:
                        pass

                    # 检查是否包含目标关键字 (如果网站接口改名了，这里会拦截不到)
                    if "getKolGlobalMaterialList" not in req_payload and "getShopGlobalMaterialList" not in req_payload:
                        return

                    body = await response.json()
                    
                    # 调试日志：打印匹配到的返回结构，看看是不是结构变了
                    print("🎯 找到目标接口数据，正在解析 JSON 结构...")
                    
                    # 这里的路径必须和你的 JSON 完全对齐：data -> globalMaterialList -> data
                    material_rows = body.get('data', {}).get('globalMaterialList', {}).get('data', [])
                    
                    if not material_rows:
                        print(f"⚠️ 警告：接口返回中没有找到素材列表，实际返回结构的外层键为: {list(body.get('data', {}).keys())}")
                        return

                    new_count = 0
                    update_count = 0
                    for row in material_rows:
                        m = row.get('material', {})
                        v_id = m.get('id', '')
                        
                        if not v_id:
                            continue
                            
                        # 提取标题
                        title = m.get('slogan') or m.get('title') or m.get('desc') or "未命名素材"
                        
                        # 尝试从不同的可能字段中提取视频链接
                        video_link = ""
                        resources = m.get('resource', [])
                        if resources and isinstance(resources, list):
                            video_link = resources[0].get('url') or resources[0].get('originalUrl', '')
                        if not video_link:
                            video_link = m.get('video_url') or m.get('origin_url') or m.get('url') or m.get('play_url', '')
                        if not video_link and m.get('video'):
                            video_obj = m.get('video', {})
                            video_link = video_obj.get('url') or video_obj.get('play_addr', '')
                            
                        new_impression = m.get('impression_inc_2y', 0)
                            
                        # 构建要保存的数据结构
                        v_info = {
                            "id": v_id,
                            "title": title,
                            "video_url": video_link,
                            "duration": m.get('duration', 0),
                            "impression": new_impression,
                            "account_tag": "default" # 可以根据需要调整
                        }
                        
                        # 保存到数据库 (DataManager内部已经处理了去重和状态更新)
                        if db.save_raw_intercept(v_info):
                            print(f"✅ 数据入库: {v_info['title'][:30]}... 曝光: {new_impression}")
                            new_count += 1
                                
                    if new_count > 0:
                        print(f"🎉 批处理完成！本次新增或更新记录数: {new_count} 条。")
                            
                except Exception as e:
                    # print(f"解析出错: {e}")
                    pass
 
        page.on("response", handle_response) 
 
        # 3. 访问初始页面 (作为大厅)
        print("正在前往有米有数控制台素材列表页...") 
        target_url = "https://console.youshu.youcloud.com/shop/x6H1I70EaO9nwVIKqF4JfA==/globalMaterial?startDate=2025-09-29&endDate=2026-03-27&daterange=-179,0"
        await page.goto(target_url, wait_until="domcontentloaded") 
         
        print("="*50)
        print("🟢 CDP 调试端口 9222 已开启！")
        print("请在影刀中配置：获取已打开的网页 -> 127.0.0.1:9222")
        print("现在你可以让影刀控制这个浏览器进行搜索和翻页了，本窗口将持续静默抓取数据...") 
        print("="*50)
        
        # 保持运行直到手动关闭
        while True:
            await asyncio.sleep(3600)
 
if __name__ == "__main__": 
    asyncio.run(main())