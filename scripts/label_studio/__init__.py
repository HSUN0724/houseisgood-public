"""Label Studio 維運工具（標籤清理）。

目前提供 `ls_remove_labels`：透過 Label Studio API 移除指定標籤或「Labeling
Interface 沒定義」的孤兒標籤的標註框，並可把變空的標註還原成未標註。

模組本身可直接執行：

    python -m scripts.label_studio.ls_remove_labels --project 2 --summary

完整說明、安全機制與疑難排解請見同目錄 README.md。
"""

__all__ = ["ls_remove_labels"]
