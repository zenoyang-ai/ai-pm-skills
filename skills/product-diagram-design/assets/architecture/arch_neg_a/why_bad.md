## 反模式：所有框一样大、没有层级

九个功能组件平铺、同尺寸、无层带/容器/系统边界，看不到任何抽象分层与职责边界，读者无法判断依赖方向与架构意图。
修复：对同一份内容叠加层带与容器、按层归位（见 after_nohierarchy）。
qa_arch 应判 FAIL（structure / layer_containment）。
