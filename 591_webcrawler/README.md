# 591租屋網爬蟲 (591web-crawler)
**使用前請先建立虛擬環境並安裝Requirement.txt**

**Before use, please install venv and requirements.txt first.** 
```bash
pip install -r requirements.txt
```

## 函式功能介紹 Functions
* **start_591crawler()** 此函式會使用下方介紹的函式，並且用迴圈把所有的資料寫到該資料夾裡

    
   ```text
   括號裡可以使用以下介紹的參數來更改，默認值也跟下方一樣
   使用後會以下jsonl檔案 (kind=房屋類型):
   1. all_house_id_{kind}.jsonl -> 裡面有房屋ID 以及當下房屋上傳/更新的日期
   2. rent_history_{kind}.jsonl -> 會回傳固定格式(house_id, 紀錄時間, 租金) 到該文件檔 以方便未來紀錄租金歷史
   3. all_house_data_{kind}.jsonl -> 裡面有跟上方順序一樣的房屋詳細資料
   4. failed_house_data_{kind}.jsonl -> 會回傳固定格式(status_code, 房子ID, 錯誤時間) 到該文件檔
   5. output/all_house_data_{YYYY_mmdd}_(五位數亂碼).json -> 爬蟲結束後會自動獲得這份檔案 將jsonl轉成json 以方便解析
   ```
   
* get_text(soup,selector) 此函式會抓取標籤裡的文字，若裡面沒東西則會顯示 **None** (不須使用)
* find_house(region=1, keyword=None, page=1, kind=(1,2,3,4)) 會回傳特定頁數的房屋ID List
    * region(縣市) 默認為台北市 1=台北市, 3=新北市, 6=桃園市, 8=台中市, 15=台南市, 17=高雄市
    * keyword(關鍵字) 默認為空
    * page(頁數) 默認為第一頁 一頁有30個房屋列表
    * kind(類型) 默認為1,2,3,4 | 1=整層住家, 2=獨立套房, 3=分租套房, 4=雅房, 8=車位, 24=其他
* get_max_pages(region=1, keyword=None, page=1, kind=(1,2,3,4)) 會回傳該搜尋結果的最大頁數
* find_houseID(id) 會搜尋指定房屋ID的詳細資料
    * 標題，房型，租金，坪數，層數，地址，交通，生活，教育，設備，最短租期，養寵物，屋況介紹以及該該房屋的所有圖片URL
* jsonl_to_json(目標檔案,輸出位置+檔案)
    * 將jsonl檔轉成json用的函式 輸出位置+檔案範例: output/all_house_data.json 會在這個資料夾的根目錄新建一個output資料夾 並把檔案轉成all_house_data.json
* export_house_data_json()
    *此函式不需使用 啟動start_591crawler()後會自動將all_house_data.jsonl轉成start_591crawler() 以方便資料解析


## 使用方法
在bash裡使用 **python main.py** 或 **python crawler/utils.py** 後，將會自動開始爬蟲。若需要改其他縣市請到**main.py**裡做修改


為了避免讓伺服器負載，再加上爬蟲的資料太大量，將會花費5-15小時進行爬蟲(視查詢的房屋數決定時間)。若要終止請在bash裡使用**Ctrl + C**。

使用 `crawl_clean_591.py --limit N` 做小量驗證時，爬蟲只讀取足以涵蓋 N 筆物件的列表頁，再抓取最多 N 筆詳細資料；不會先掃描整個縣市的所有列表頁。完整爬取仍不設定 `--limit`。

若需重新抓取既有房源詳情（例如補上地址），可加 `--refresh-details`。搭配 `--missing-address-only` 可只補抓地址缺漏的房源；若街道地址因隱私未公開，會以 591 麵包屑中的行政區填入。完成後以輸出的 `all_house_data_merged.json` 重新匯入資料庫。

## 待新增功能
目前還少了比對ID的房屋上傳/更新日期的功能， 未來將會新增使其自動化並且記錄房租增幅的紀錄。

## 已知問題
如果網頁傳回403 / 404，會在資料裡面新增一行"null"

暫時加入if else偵測status_code 如果是403/404 則會回傳以下資料到failed_house_data.jsonl
```python
"house_id": id,
"status_code": status_code,
"failed_time": YYYY-MM-DD HH:MM:SS
```
並且還會再傳house_id到failed_hose_id.jsonl
