# 甲骨文 ARM 抢容量

每 30 分钟自动尝试创建 Oracle Cloud 新加坡区免费 ARM 实例
(VM.Standard.A1.Flex,2 OCPU / 12GB,Ubuntu 24.04,100GB 引导卷,公共 IPv4)。
已有 A1 实例时自动停止;容量不足时等下次重试;抢到后请停用 workflow 并删除 API 密钥。

需要的 GitHub Secrets(Settings → Secrets and variables → Actions):
- OCI_USER / OCI_TENANCY / OCI_FINGERPRINT:甲骨文 API 密钥配置预览里的对应值
- OCI_PRIVATE_KEY:下载的 API 私钥文件全部内容
- SSH_PUBLIC_KEY:SSH 公钥文件全部内容(不是私钥)
