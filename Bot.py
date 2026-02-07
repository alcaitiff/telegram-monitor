import os
import time
import asyncio
import re
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from telegram import Bot
from telegram.request import HTTPXRequest
from dotenv import load_dotenv
from threading import Thread
from queue import Queue

# Load environment variables
load_dotenv()
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_USER_ID = int(os.getenv("TELEGRAM_USER_ID"))
WATCHED_FOLDER = os.getenv("WATCHED_FOLDER", "/watched")

# Init Telegram bot
request = HTTPXRequest(connect_timeout=10, read_timeout=30)
bot = Bot(token=TELEGRAM_TOKEN, request=request)

# Queue for new files
file_queue = Queue()

class FileHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.is_directory:
            return
        print(f"📥 File queued: {event.src_path}")
        file_queue.put(event.src_path)

async def send_files():
    while True:
        filepath = await asyncio.to_thread(file_queue.get)
        try:
            print(f"⏳ Waiting for file to stabilize: {filepath}")
            if not await wait_until_stable(filepath):
                print(f"⚠️ File not stable or timeout: {filepath}")
                continue
            
            print(f"⏳ Waiting briefly before sending: {filepath}")
            await asyncio.sleep(5)  # <-- give OS buffer time

            print(f"🚀 Sending file: {filepath}")
            with open(filepath, 'rb') as f: # open the file
                file_lower = filepath.lower()
                
                #match case doesn't really support regex, so we use ...this
                match True:
                    case _ if re.search(r'\.(png|jpg|jpeg|webp|bmp|gif)$', file_lower): #image send_photo
                        print(f"📸 Detected image file: {filepath}")
                        await bot.send_photo(
                            chat_id=TELEGRAM_USER_ID,
                            photo=f 
                        )

                    case _: #default send_document
                        print(f"📄 Detected other document file: {filepath}")
                        await bot.send_document(
                            chat_id=TELEGRAM_USER_ID,
                            document=f,
                            filename=os.path.basename(filepath)
                        )

            print(f"✅ Sent file: {filepath}")
        except Exception as e:
            print(f"❌ Error sending {filepath}: {e}")
        finally:
            file_queue.task_done()


async def wait_until_stable(filepath, timeout=10, stable_seconds=2):
    """Wait until file size stays the same for `stable_seconds`."""
    last_size = -1
    stable_for = 0
    start = time.time()

    while time.time() - start < timeout:
        try:
            current_size = os.path.getsize(filepath)
        except FileNotFoundError:
            return False  # file deleted during wait

        if current_size == last_size:
            stable_for += 1
            if stable_for >= stable_seconds:
                return True
        else:
            stable_for = 0
            last_size = current_size

        await asyncio.sleep(1)

    return False


def start_watchdog():
    event_handler = FileHandler()
    observer = Observer()
    observer.schedule(event_handler, WATCHED_FOLDER, recursive=True) # I want all subfolders!
    observer.start()
    print(f"👀 Watching folder: {WATCHED_FOLDER} (including subfolders)")
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()

if __name__ == "__main__":
    # Start watchdog in a thread
    Thread(target=start_watchdog, daemon=True).start()
    # Run the async send loop
    asyncio.run(send_files())
