# BlackHole3D · Tạo và vẽ lưới với Baseline và Linspace

## 1. Luồng thực thi trước và sau

| Mốc | Phiên bản | Mã nguồn |
|---|---|---|
| Trước | **Baseline** | [`src/baseline/black_hole.cpp`](../src/baseline/black_hole.cpp) |
| Sau | **Linspace** | [`src/black_hole.cpp`](../src/black_hole.cpp) |

Trong cả hai phiên bản, `main()` gọi `generateGrid(objects)` để chuẩn bị lưới, tính ma trận camera `viewProj` rồi gọi `drawGrid(viewProj)`. Sau khi vẽ lưới, ứng dụng mới tính và ghép ảnh ray tracing.

### Baseline · Dựng lại lưới mỗi khung hình

[`main()`, dòng 690–700](../src/baseline/black_hole.cpp#L690-L700) gọi [`generateGrid()`, dòng 229–299](../src/baseline/black_hole.cpp#L229-L299) kể cả khi chỉ có camera thay đổi. CPU tạo lại cả đỉnh lẫn chỉ số rồi gửi hai mảng lên GPU.

```mermaid
flowchart TD
    A["generateGrid(objects)"] --> B["Tính X, Z và đặt y = 0 cho từng đỉnh"]
    B --> C["Cộng độ võng do từng vật thể gây ra"]
    C --> D["Tạo 2.500 chỉ số cho 676 đỉnh"]
    D --> E["Gửi đỉnh và chỉ số, cấu hình thuộc tính đỉnh"]
    E --> F["main() tính viewProj"]
    F --> G["drawGrid() tra vị trí uniform, gửi ma trận và vẽ lưới"]
```

### Linspace · Tách khởi tạo, cập nhật và vẽ

[`main()`, dòng 837–848](../src/black_hole.cpp#L837-L848) vẫn gọi [`generateGrid()`, dòng 349–394](../src/black_hole.cpp#L349-L394) mỗi khung hình. Hàm chọn một trong ba cách xử lý tùy vào lần gọi và dữ liệu vật thể.

```mermaid
flowchart TD
    A["generateGrid(objects)"] --> B{"gridVAO == 0?"}
    B -->|Có| C["initGrid() tạo lưới phẳng và gửi chỉ số"]
    B -->|Không| D{"gridChanged(objects)?"}
    C --> E["Đặt lại y và cộng độ võng theo từng vật thể"]
    D -->|Có| E
    D -->|Không| F["Dùng lại dữ liệu trên GPU"]
    E --> G["Gửi các đỉnh và lưu gridObjects"]
    G --> H["main() tính viewProj"]
    F --> H
    H --> I["drawGrid() gửi ma trận và vẽ lưới"]
    classDef once fill:#e9f1fb,stroke:#34618d,color:#163657
    classDef reuse fill:#dff5eb,stroke:#26705b,color:#124735
    class C once
    class F reuse
```

| Trường hợp | Khởi tạo hình học | Tính độ võng | Dữ liệu lưới gửi lên GPU | Vẽ lưới |
|---|---|---|---|---|
| Lần đầu, kể cả khi `objects` rỗng | Có | Có, `y = 0` khi `objects` rỗng | Chỉ số và đỉnh | Có |
| Dãy `(X, Z, mass)` thay đổi | Không | Có | Toàn bộ đỉnh | Có |
| Đầu vào của lưới giữ nguyên, kể cả khi camera di chuyển | Không | Không | Không gửi lại đỉnh hay chỉ số | Có |

## 2. Những thay đổi trong mã nguồn

### 2.1. Giữ dữ liệu lưới trong `Engine`

**Baseline** · `vertices` và `indices` là hai biến cục bộ. Mỗi lần `generateGrid()` kết thúc, cả hai vector bị hủy. Các đối tượng OpenGL đã được giữ trong [`Engine`, dòng 164–167](../src/baseline/black_hole.cpp#L164-L167).

[`Engine::generateGrid()` · Baseline · dòng 233–234](../src/baseline/black_hole.cpp#L233-L234)

```cpp
        vector<vec3> vertices;
        vector<GLuint> indices;
```

**Linspace** · `gridVertices` giữ các đỉnh qua nhiều khung hình. `gridObjects` lưu bản sao danh sách vật thể tại lần gửi đỉnh gần nhất. `gridViewProjLocation` lưu vị trí của biến `viewProj` trong shader.

[`Engine` · Linspace · dòng 196–202](../src/black_hole.cpp#L196-L202)

```cpp
    GLint gridViewProjLocation = -1;
    GLuint gridVAO = 0;
    GLuint gridVBO = 0;
    GLuint gridEBO = 0;
    int gridIndexCount = 0;
    std::vector<glm::vec3> gridVertices;
    std::vector<ObjectData> gridObjects;
```

`gridVAO` lưu cách đọc dữ liệu đỉnh. `gridVBO` chứa các bộ tọa độ `(X, y, Z)` trên GPU. `gridEBO` chứa các cặp chỉ số nối đỉnh thành đường. Sau khi gửi chỉ số vào `gridEBO`, CPU có thể giải phóng vector `indices`.

### 2.2. Kiểm tra đầu vào trước khi tính lại

**Baseline** · [`generateGrid()`, dòng 229–241](../src/baseline/black_hole.cpp#L229-L241) đi thẳng vào vòng lặp tạo đỉnh. Sau khi tính xong lưới, ba điều kiện dưới đây giúp tránh tạo lại các đối tượng OpenGL.

[`Engine::generateGrid()` · Baseline · dòng 281–283](../src/baseline/black_hole.cpp#L281-L283)

```cpp
        if (gridVAO == 0) glGenVertexArrays(1, &gridVAO);
        if (gridVBO == 0) glGenBuffers(1, &gridVBO);
        if (gridEBO == 0) glGenBuffers(1, &gridEBO);
```

**Linspace** · Điều kiện `gridVAO == 0` chuyển lên đầu `generateGrid()`. Nhánh đầu gọi `initGrid()` rồi tiếp tục tính độ võng. Từ lần thứ hai, nếu `gridChanged(objects)` trả về `false`, lệnh `return` chỉ kết thúc `generateGrid()`. `main()` vẫn vẽ lưới với camera hiện tại.

[`Engine::generateGrid()` · Linspace · dòng 349–354](../src/black_hole.cpp#L349-L354)

```cpp
    void generateGrid(const std::vector<ObjectData> &objects)
    {
        if (gridVAO == 0)
            initGrid();
        else if (!gridChanged(objects))
            return;
```

[`Engine::gridChanged()` · Linspace · dòng 331–346](../src/black_hole.cpp#L331-L346)

```cpp
    bool gridChanged(const std::vector<ObjectData> &objects) const
    {
        if (objects.size() != gridObjects.size())
            return true;

        for (std::size_t i = 0; i < objects.size(); ++i)
        {
            const auto &obj = objects[i];
            const auto &previous = gridObjects[i];
            if (obj.posRadius.x != previous.posRadius.x ||
                obj.posRadius.z != previous.posRadius.z ||
                obj.mass != previous.mass)
                return true;
        }
        return false;
    }
```

Hàm so sánh số lượng vật thể trước, sau đó so sánh từng bộ `(posRadius.x, posRadius.z, mass)` theo thứ tự trong danh sách. Ví dụ, đổi riêng `posRadius.y`, `posRadius.w`, màu hoặc vận tốc không làm thay đổi độ võng. Đổi chỗ hai vật thể có bộ giá trị khác nhau sẽ kích hoạt tính lại để giữ đúng thứ tự cộng.

### 2.3. Tính trước tọa độ X–Z bằng Linspace

**Baseline** · Với mỗi cặp `(x, z)`, CPU tính hai tọa độ ngay trong vòng lặp tạo đỉnh.

[`Engine::generateGrid()` · Baseline · dòng 230–231](../src/baseline/black_hole.cpp#L230-L231)

```cpp
        const int gridSize = 25;
        const float spacing = 1e10f;  // tweak this
```

[`Engine::generateGrid()` · Baseline · dòng 236–241](../src/baseline/black_hole.cpp#L236-L241)

```cpp
        for (int z = 0; z <= gridSize; ++z) {
            for (int x = 0; x <= gridSize; ++x) {
                float worldX = (x - gridSize / 2) * spacing;
                float worldZ = (z - gridSize / 2) * spacing;

                float y = 0.0f;
```

**Linspace** · [Dòng 4](../src/black_hole.cpp#L4) thêm `#include <array>`. `initGrid()` tạo 26 mẫu cách đều theo [hướng dẫn linspace](guide_linspace_for_grid.md). Cả hai trục dùng chung bảng `gridAxis`. Vòng ngoài đọc `worldZ` một lần cho mỗi hàng, vòng trong đọc `worldX` theo cột.

[`Engine::initGrid()` · Linspace · dòng 276–294](../src/black_hole.cpp#L276-L294)

```cpp
        constexpr int gridSize = 25;
        constexpr float spacing = 1e10f; // meters

        // Both axes share 26 evenly spaced samples. Keep B0's integer division
        // so index 12 is zero and the range is [-12, 13] times spacing.
        std::array<float, gridSize + 1> gridAxis{};
        for (int i = 0; i <= gridSize; ++i)
            gridAxis[i] = (i - gridSize / 2) * spacing;

        gridVertices.reserve((gridSize + 1) * (gridSize + 1));
        for (int z = 0; z <= gridSize; ++z)
        {
            const float worldZ = gridAxis[z];
            for (int x = 0; x <= gridSize; ++x)
            {
                const float worldX = gridAxis[x];
                gridVertices.emplace_back(worldX, 0.0f, worldZ);
            }
        }
```

**Ví dụ tại đỉnh 325.** Với `x = 13` và `z = 12`, chỉ số đỉnh là `12 × 26 + 13 = 325`. Sơ đồ sau chỉ xét hai tọa độ cố định X và Z.

```mermaid
flowchart LR
    subgraph oldAxis["Baseline · mỗi khung hình"]
        direction TB
        A["x = 13, z = 12"] --> B["X = (13 − 12) × spacing"]
        A --> C["Z = (12 − 12) × spacing"]
    end
    subgraph newAxis["Linspace · một lần trong initGrid()"]
        direction TB
        D["Tính gridAxis[i] với i từ 0 đến 25"] --> E["X = gridAxis[13]"]
        D --> F["Z = gridAxis[12]"]
    end
    B --> G["X = 10¹⁰ m, Z = 0 m"]
    C --> G
    E --> G
    F --> G
```

Cả hai phiên bản đều trừ kết quả chia nguyên `25 / 2 = 12` khỏi chỉ số trục rồi mới nhân với `spacing`. Vì vậy, mỗi trục đi từ `-12 × spacing` đến `13 × spacing` và đỉnh 324 vẫn nằm tại `X = Z = 0`. Bảng `gridAxis` chỉ tồn tại trong `initGrid()`. Các tọa độ đã được lưu trong `gridVertices`.

### 2.4. Đảo thứ tự vòng lặp tính độ võng

Bán kính Schwarzschild `r_s` phụ thuộc vào khối lượng của vật thể. Khoảng cách `dist` phụ thuộc vào cả vật thể và đỉnh. Vì vậy, có thể đưa phép tính `r_s` ra ngoài vòng lặp đỉnh trong khi vẫn tính `dist` cho từng cặp.

```mermaid
flowchart TB
    subgraph oldWarp["Baseline · đỉnh ở vòng ngoài"]
        direction TB
        A["Chọn một đỉnh, đặt y = 0"] --> B["Chọn từng vật thể"]
        B --> C["Tính r_s, dist và độ võng rồi cộng vào y"]
        C -->|Còn vật thể| B
        C -->|Hết vật thể| D["Thêm đỉnh vào vertices"]
        D -->|Còn đỉnh| A
    end
    subgraph newWarp["Linspace · vật thể ở vòng ngoài"]
        direction TB
        E["Đặt y của mọi đỉnh về 0"] --> F["Chọn một vật thể, tính r_s"]
        F --> G["Chọn từng đỉnh"]
        G --> H["Tính dist và độ võng rồi cộng vào vertex.y"]
        H -->|Còn đỉnh| G
        H -->|Hết đỉnh, còn vật thể| F
    end
```

**Baseline** · Đoạn dưới nằm trong hai vòng lặp `z` và `x` ở mục 2.3. Với mỗi đỉnh, hàm tính lại `r_s` cho từng vật thể, cộng độ võng vào biến cục bộ `y` rồi mới thêm đỉnh vào `vertices`.

[`Engine::generateGrid()` · Baseline · dòng 244–264](../src/baseline/black_hole.cpp#L244-L264)

```cpp
                for (const auto& obj : objects) {
                    vec3 objPos = vec3(obj.posRadius);
                    double mass = obj.mass;
                    double radius = obj.posRadius.w;

                    double r_s = 2.0 * G * mass / (c * c);
                    double dx = worldX - objPos.x;
                    double dz = worldZ - objPos.z;
                    double dist = sqrt(dx * dx + dz * dz);

                    // prevent sqrt of negative or divide-by-zero (inside or at the black hole center)
                    if (dist > r_s) {
                        double deltaY = 2.0 * sqrt(r_s * (dist - r_s));
                        y += static_cast<float>(deltaY) - 3e10f;
                    } else {
                        // 🔴 For points inside or at r_s: make it dip down sharply
                        y += 2.0f * static_cast<float>(sqrt(r_s * r_s)) - 3e10f;  // or add a deep pit
                    }
                }

                vertices.emplace_back(worldX, y, worldZ);
```

**Linspace** · Hàm đặt lại độ cao của mọi đỉnh trước khi duyệt vật thể để tránh cộng dồn từ khung hình cũ. Mỗi vật thể có một giá trị `r_s` dùng chung cho tất cả các đỉnh. Biến `radius` cũ được bỏ vì cả hai nhánh đều dùng `r_s` tính từ khối lượng.

[`Engine::generateGrid()` · Linspace · dòng 357–387](../src/black_hole.cpp#L357-L387)

```cpp
        for (auto &vertex : gridVertices)
            vertex.y = 0.0f;

        // Compute the Schwarzschild radius once per object instead of once per vertex.
        // Each vertex still sums the same contributions in the same object order.
        for (const auto &obj : objects)
        {
            const glm::vec3 objPos = glm::vec3(obj.posRadius);
            const double mass = obj.mass;
            const double r_s = 2.0 * G * mass / (c * c);

            for (auto &vertex : gridVertices)
            {
                const double dx = vertex.x - objPos.x;
                const double dz = vertex.z - objPos.z;
                const double dist = std::sqrt(dx * dx + dz * dz);

                // Outside r_s the height depends on distance in the X-Z plane.
                // At or inside r_s use B0's fixed height. Both branches subtract
                // the 3e10 m offset for each object before adding to the vertex.
                if (dist > r_s)
                {
                    const double deltaY = 2.0 * std::sqrt(r_s * (dist - r_s));
                    vertex.y += static_cast<float>(deltaY) - 3e10f;
                }
                else
                {
                    vertex.y += 2.0f * static_cast<float>(std::sqrt(r_s * r_s)) - 3e10f;
                }
            }
        }
```

- Khi `dist > r_s`, độ võng phụ thuộc vào khoảng cách trên mặt phẳng X–Z. Khi `dist <= r_s`, nhánh `else` dùng giá trị cố định theo `r_s` để tránh lấy căn của một số âm.
- Mỗi đỉnh vẫn nhận các số hạng theo thứ tự trong `objects`. Cả hai nhánh đều trừ `3e10f` cho **từng vật thể** trước khi cộng vào độ cao.
- Với 676 đỉnh và 3 vật thể, Baseline thực hiện biểu thức tính `r_s` ở 2.028 cặp đỉnh–vật thể. Linspace tính `r_s` 3 lần và vẫn tính 2.028 khoảng cách trong mỗi lần cập nhật.

### 2.5. Tách chỉ số cố định khỏi dữ liệu đỉnh

**Baseline** · [Vòng lặp tạo chỉ số, dòng 269–278](../src/baseline/black_hole.cpp#L269-L278) chạy mỗi khung hình. Sau đó, `generateGrid()` gửi cả hai mảng và thiết lập lại thuộc tính đỉnh.

[`Engine::generateGrid()` · Baseline · dòng 287–296](../src/baseline/black_hole.cpp#L287-L296)

```cpp
        glBindBuffer(GL_ARRAY_BUFFER, gridVBO);
        glBufferData(GL_ARRAY_BUFFER, vertices.size() * sizeof(vec3), vertices.data(), GL_DYNAMIC_DRAW);

        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, gridEBO);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, indices.size() * sizeof(GLuint), indices.data(), GL_STATIC_DRAW);

        glEnableVertexAttribArray(0); // location = 0
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, sizeof(vec3), (void*)0);

        gridIndexCount = indices.size();
```

**Linspace** · Vòng lặp chuyển vào `initGrid()`. Hàm dành trước chỗ cho `25 × 25 × 4 = 2.500` chỉ số. Mỗi ô đóng góp hai đoạn thẳng từ đỉnh `i` tới đỉnh bên phải và đỉnh cùng cột ở hàng kế tiếp.

[`Engine::initGrid()` · Linspace · dòng 298–311](../src/black_hole.cpp#L298-L311)

```cpp
        std::vector<GLuint> indices;
        indices.reserve(gridSize * gridSize * 4);
        for (int z = 0; z < gridSize; ++z)
        {
            for (int x = 0; x < gridSize; ++x)
            {
                int i = z * (gridSize + 1) + x;
                indices.push_back(i);
                indices.push_back(i + 1);

                indices.push_back(i);
                indices.push_back(i + gridSize + 1);
            }
        }
```

Ví dụ, `i = 324` tạo hai đoạn `324 → 325` và `324 → 350`. Điều kiện `< gridSize` giữ nguyên biên hở của lưới cũ. Đỉnh 675 có trong mảng đỉnh nhưng không xuất hiện trong mảng chỉ số.

**Khởi tạo một lần** · `initGrid()` thiết lập thuộc tính 0 gồm ba số `float`, gửi chỉ số vào `gridEBO` và lưu số chỉ số trong `gridIndexCount`.

[`Engine::initGrid()` · Linspace · dòng 314–327](../src/black_hole.cpp#L314-L327)

```cpp
        glGenVertexArrays(1, &gridVAO);
        glGenBuffers(1, &gridVBO);
        glGenBuffers(1, &gridEBO);
        glBindVertexArray(gridVAO);

        glBindBuffer(GL_ARRAY_BUFFER, gridVBO);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, sizeof(glm::vec3), nullptr);

        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, gridEBO);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, indices.size() * sizeof(GLuint), indices.data(),
                     GL_STATIC_DRAW);
        gridIndexCount = static_cast<int>(indices.size());
        glBindVertexArray(0);
```

**Khi cần cập nhật** · `generateGrid()` chỉ sửa `y` trên CPU nhưng mỗi lần gửi vẫn chuyển đủ 676 bộ `(X, y, Z)` lên `gridVBO`. Sau đó hàm lưu `objects` cho lần so sánh kế tiếp.

[`Engine::generateGrid()` · Linspace · dòng 390–393](../src/black_hole.cpp#L390-L393)

```cpp
        glBindBuffer(GL_ARRAY_BUFFER, gridVBO);
        glBufferData(GL_ARRAY_BUFFER, gridVertices.size() * sizeof(glm::vec3), gridVertices.data(),
                     GL_DYNAMIC_DRAW);
        gridObjects = objects;
```

### 2.6. Tra vị trí `viewProj` một lần, gửi ma trận mỗi khung hình

**Baseline** · Mỗi lần vẽ, `glGetUniformLocation` tìm vị trí của `viewProj` theo tên ngay trong lệnh gửi ma trận.

[`Engine::drawGrid()` · Baseline · dòng 301–304](../src/baseline/black_hole.cpp#L301-L304)

```cpp
        glUseProgram(gridShaderProgram);
        glUniformMatrix4fv(glGetUniformLocation(gridShaderProgram, "viewProj"),
                        1, GL_FALSE, glm::value_ptr(viewProj));
        glBindVertexArray(gridVAO);
```

**Linspace** · Hàm khởi tạo `Engine` tra vị trí một lần sau khi liên kết shader lưới. Vị trí này còn hiệu lực cho đến khi chương trình shader được liên kết lại.

[`Engine::Engine()` · Linspace · dòng 242–244](../src/black_hole.cpp#L242-L244)

```cpp
        gridShaderProgram = CreateShaderProgram("grid.vert", "grid.frag");
        // The uniform location stays valid until the program is linked again.
        gridViewProjLocation = glGetUniformLocation(gridShaderProgram, "viewProj");
```

`drawGrid()` dùng lại vị trí đã lưu. Giá trị ma trận vẫn lấy từ camera ở từng khung hình.

[`Engine::drawGrid()` · Linspace · dòng 399–407](../src/black_hole.cpp#L399-L407)

```cpp
        glUseProgram(gridShaderProgram);
        glUniformMatrix4fv(gridViewProjLocation, 1, GL_FALSE, glm::value_ptr(viewProj));
        glBindVertexArray(gridVAO);

        glDisable(GL_DEPTH_TEST);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);

        glDrawElements(GL_LINES, gridIndexCount, GL_UNSIGNED_INT, 0);
```

Cả [Baseline, dòng 306–313](../src/baseline/black_hole.cpp#L306-L313) và [Linspace, dòng 403–410](../src/black_hole.cpp#L403-L410) đều tắt kiểm tra độ sâu, bật hòa trộn alpha, vẽ 1.250 đoạn bằng một lệnh `glDrawElements` rồi bật lại kiểm tra độ sâu. Khi người dùng xoay camera, `viewProj` thay đổi và lưới được vẽ theo góc nhìn mới dù các đỉnh trên GPU giữ nguyên.
