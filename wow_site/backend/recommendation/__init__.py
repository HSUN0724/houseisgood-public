"""需求比對與評分規則。

這個 package 只放規則本身：需求的詞彙、比對、文字依據與分數。資料從哪裡來
（repository）、怎麼序列化成 HTTP 回應（schemas）都由呼叫端負責，因此本
package **不 import** `backend.repositories`、`backend.services`、`backend.schemas`
——依賴方向永遠是「外層 import 這裡」，不是反過來。
"""
