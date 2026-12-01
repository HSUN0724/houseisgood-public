# WOW 挖屋會員影片場景

來源：使用者提供的 houseisgood-main-20261102T135109Z-1-001.zip，僅整合會員動畫與素材。

- `assets/scene-idle.webp`：靜態背景、影片無法播放及減少動態效果時使用。
- `assets/cat-idle.mp4`：待機循環；靜音且支援行動裝置行內播放。
- `assets/cat-error.mp4`：登入 API 失敗時播放，結束後返回待機，表單與錯誤訊息維持可操作。
- `assets/cat-success.mp4`：登入 API 成功後播放，結束後保留 1.25 秒進門縮放，再導向找房頁。

`components/AuthScene.tsx` 管理影片生命週期。影片播放遭拒或成功影片載入失敗時放行；影片停滯最多等待 5 秒，再以 1.25 秒縮放完成轉場。元件卸載時停止播放並結束等待。

會員請求仍由現有登入、註冊、忘記密碼與重設密碼頁呼叫後端。房客／房東選擇、Email 驗證、session 與密碼重設流程保留。

舊 Canvas 圖集與 `animation.js` 保留供回溯，目前會員畫面不再載入；舊圖集測試仍可獨立驗證。

測試：`npm run test:ui -- components/AuthIntegration.test.tsx`。
手動驗收：待機影片循環；錯誤密碼顯示錯誤並播放驚嚇；正確登入播放進門影片後導向 `/search`；減少動態效果時直接導向；註冊不播放成功登入動畫。

## 導覽與成功轉場修正
頂部為品牌首頁與找房、比較、收藏、AI 小助手，登入／註冊留在表單頁籤。成功登入後移除互動表單；影片只顯示門與完整貓咪區域，避免顯示素材內建的假表單。右側使用 `assets/scene-clean.png` 的牆面與植栽。

影片不使用半透明交叉淡入；支援時等第一個可呈現影格再切換，保留待機與尾巴完整顯示。手機沿用相同場景比例及裁切。

`scene-clean.png` 使用內建 imagegen 工具編輯 `scene-idle.webp`，只用於右側場景補景。生成指示：移除右側奶油色登入註冊卡片，補齊原畫風的外牆、植栽和地面；保留左側貓咪、門、招牌、光影和畫面位置，維持 1536×1024。原始素材保留。

生成提示詞（內建 imagegen）：
> Edit target: supplied 1536x1024 illustrated WOW house entrance scene. Precise object removal for website background. Remove ONLY the entire large cream login/register UI card occupying x930..1455 y160..930 and reconstruct the concealed house exterior wall, a little greenery and pavement consistently with the existing warm watercolor illustrated house facade. No text, form, card or rectangle in that right area. Preserve exactly the left 60% of the image including cat, tail, green door, mailbox, Chinese wall text, lighting and framing. Preserve top navigation bar and logo exactly. Keep canvas 1536x1024 and all object positions unchanged. Output the cleaned full scene, not a mockup.

## 原圖 Logo 與待機尾巴修正
- `assets/wow-logo-original.jpg`：使用者提供的 S__294387719.jpg，逐位元組複製，未重畫或變更圖案；導覽列直接顯示此圖。
- `assets/cat-idle-opaque-tail.mp4`：由原始待機影片修正門左緣的半透明尾巴殘影。保留 72 格、24 FPS、3 秒長度與擺動節奏，原始 `cat-idle.mp4` 留存。
- 修正工具為 `scripts/repair_auth_idle_tail.py`，需 NumPy 與 FFmpeg；不參與網站執行，也不增加使用者端逐格處理。使用相同影片中尾巴移開時的背景估計遮罩，移除小型雜訊與不相連背景區塊，只在門左緣恢復近黑色。
- 重新產生：`python scripts/repair_auth_idle_tail.py --ffmpeg /path/to/ffmpeg`。

## 登入成功的尾巴修正
`assets/cat-success-opaque-tail.mp4` 接續修正走進門時的淡色尾巴，原始成功影片保留。僅處理跨門邊時（0.45～1.1 秒）尾巴左緣的殘影，跟隨尾巴高度限制修補範圍，不改後半段室內光線、走路節奏或縮放轉場；保留 52 格、24 FPS。
重新產生：`python scripts/repair_auth_idle_tail.py --ffmpeg /path/to/ffmpeg --clip success`。

## 註冊頁與回頭影格更新
註冊頁不再顯示帳號身分、房客或房東選項，註冊請求省略 `is_landlord`，使用後端預設值 `false`。既有會員身分、資料庫欄位與後端 API 相容性保留。
成功影片另涵蓋回頭階段（0.28～1.1 秒）：依尾巴移動範圍與相連的黑毛輪廓修補淡色邊緣，避免把開門光影當成尾巴；原始影片保留。
