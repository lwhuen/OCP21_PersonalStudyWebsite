# OCP 21 考綱覆蓋檢查

八週筆記已經有主要範疇嘅學習路線。以下係逐範疇核對，方便你喺 1 月底前找出第一輪缺口。覆蓋指筆記有講解或練習，掌握程度用自己寫程式同 timed mock 驗證。

核對依據係 [Boyarsky 同 Selikoff 嘅 1Z0-830 Study Guide 同勘誤](https://www.selikoff.net/ocp21/)，以及各週筆記內嘅章節對照。[Oracle 官方考試頁](https://education.oracle.com/ouexam-pexam_1z0-830/pexam_1Z0-830) 未能取得完整考綱，以下屬備考內容審閱。

| 範疇 | 網站有咩 | 下一輪做咩 |
|---|---|---|
| 數值、文字、日期時間 | [第 1 週](Week-01-notes.html)有 primitives、wrappers、casting、promotion、Math；[第 2 週](Week-02-notes.html)有 String、StringBuilder、text blocks；[第 5 週](Week-05-notes.html)有日期時間、時區、DST | 用 `final` 常數同普通變數比較 narrowing，再練 `Period` 同 `Duration` |
| 程式流程 | [第 1 週](Week-01-notes.html)有條件、switch、迴圈、break、continue；[第 4 週](Week-04-notes.html)有 record patterns 同 `when` | 將 pattern dominance、exhaustiveness 同 `case null` 放入同一組混合題 |
| 物件導向 | [第 2–4 週](Week-02-notes.html)有 overload、varargs、pass-by-value、scope、初始化、回收、封裝、不可變物件、繼承、多型、介面、enum、records、sealed 同 nested classes | [第 3 週](Week-03-notes.html)重畫初始化順序；[第 4 週](Week-04-notes.html)比較覆寫、隱藏同參考型別 |
| 例外 | [第 5 週](Week-05-notes.html)有 checked/unchecked、multi-catch、finally、try-with-resources 同 suppressed exceptions | 混合測試資源關閉次序同 primary exception |
| Arrays、collections、generics | [第 2 週](Week-02-notes.html)有 arrays；[第 6 週](Week-06-notes.html)有 List、Set、Map、Deque、排序、sequenced collections 同泛型 | 補練 Queue 方法嘅空佇列行為，並用 wildcard 解釋可讀／可寫型別 |
| Lambdas、streams | [第 7 週](Week-07-notes.html)有 functional interfaces、method references、Optional、primitive streams、filter/map/reduce、grouping/partitioning 同 parallel streams | 比較有副作用嘅操作同合法 reduction，再重做平行流題 |
| 打包、部署、模組 | [第 8 週](Week-08-notes.html)有 JPMS、服務、遷移、JAR、jlink | 用終端砌一次 provider/consumer，同時比較 module path 同 classpath |
| Concurrency | [第 8 週](Week-08-notes.html)有 platform/virtual threads、executors、Future、locks、atomics、concurrent collections；[第 7 週](Week-07-notes.html)有 parallel streams | 比較 executor 嘅正常關閉同 interrupt 請求，練習辨認競態 |
| I/O 同 NIO.2 | [第 8 週](Week-08-notes.html)有 byte/character streams、serialization、Path 同 Files | 實測 console 有／無嘅情況、檔案屬性同目錄 walk |
| Localization | [第 8 週](Week-08-notes.html)有 Locale、resource bundles、數字／貨幣／日期格式同 MessageFormat | 逐個移除語言檔同 key，驗證 bundle 選擇同 parent fallback |
| 常用 annotations | [第 8 週](Week-08-notes.html)集中介紹用途 | 用 `javac -Xlint:unchecked` 練習辨認泛型 varargs 警告同 `@SafeVarargs` 使用條件 |

補缺口時用 [溫習策略](strategy.html) 嘅 45 分鐘深究時段。用 Concept Notes 解釋點解，再喺 Exam Notes 留一條規則同一個易錯變體。JDBC 按本網站採用嘅 Java SE 21 指南放喺備考範圍之外。
