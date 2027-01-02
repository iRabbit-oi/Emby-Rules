# Quantumult X 分流与重写修复

只跟踪[墨鱼公开配置](https://ddgksf2013.top/Profile/QuantumultX.conf)的变化。这个目录没有可直接关联的完整配置。请勿在这里提交设备导出、订阅令牌、私人 DNS 地址、证书或私钥。

## 更新方式

- [检查记录](https://github.com/iRabbit-oi/Emby-Rules/actions/workflows/qx-watch.yml)计划每 15 分钟生成一次。GitHub 可能延迟或暂停定时任务。检查任务只有读取权限，不能直接变更分流。
- baseline.json 记录审核过的上游版本、公开资源地址、解析开关及配置段摘要。watch.py 比较上游与此基准，不执行下载的脚本。原地址内的规则内容由圈 X 按各订阅的更新时间刷新。
- fixes.json 是已核实的修复清单，初始清单为空。只接受同一来源的既有资源地址修复或解析兼容性修复。按顺序追加，保留旧条目，便于从不同版本升级。新增、删除、跨来源迁移、DNS、证书、策略选择及其他行为变更都要单独评估。
- 只有受信设备上的本地程序才能读取个人配置。保持原配置备份，在单独的私有位置生成结果。不要将 JSON、代码或上游原版链接用作个人订阅。

## 核对和应用

需要 Python 3.9 或更新版，无第三方依赖。以下命令从仓库根目录运行，后两个绝对路径须替换为自己的私有路径。

```sh
python3 QuantumultX/test_sync.py
python3 QuantumultX/watch.py
python3 QuantumultX/merge.py /private/input.conf /private/output.conf
```

merge.py 不联网。它逐条比对 filter_remote、rewrite_remote 中完整 URL 和 opt-parser 值，只有唯一匹配且没有重复目标时才处理。保留自定义参数、策略、开关、顺序、注释及其他配置段。格式或校验失败时停止，已生成的文件不变。若原地址或解析设置已自行修改，跳过该条。首次使用前应在私有设备上验证结果，保留上一份可用配置。

## 维护修复清单

每项修复只有 section、old、new、old_parser、new_parser 五个键。old 和 new 必须是同一受信来源的公开 HTTPS 资源，两个解析选项都为布尔值。更新前核对作者变更说明、目标资源、兼容性和测试结果。仅在完成核对后更新基准。公开仓库内严禁保存私人配置，即使仓库历史中的旧文件也可能被读取。
