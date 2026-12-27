# BlackHole3D · Thiết kế linspace giữ nguyên lưới B0

## 1. Lý thuyết linspace

### 1.1. Từ hai đầu mút đến một dãy tọa độ

Với hai đầu mút $a$, $b$ và $N\geq 2$ mẫu, `linspace` chia đoạn $[a,b]$ thành $N-1$ khoảng bằng nhau. Bước lấy mẫu $\Delta$ và tọa độ của mẫu thứ $i$, tính từ chỉ số 0, là

$$
\Delta=\frac{b-a}{N-1},\qquad
p_i=a+i\Delta,\qquad i=0,1,\ldots,N-1.
$$

Ví dụ, `linspace(-2, 3, 6)` tạo sáu mẫu $(-2,-1,0,1,2,3)$ với năm khoảng. Mẫu ở chỉ số 2 bằng 0, trong khi trung điểm của đoạn là $0{,}5$. **Các mẫu cách đều vẫn có thể nằm trên một miền bất đối xứng qua gốc.**

Quy ước lấy cả hai đầu mút tương ứng với các tham số `start`, `stop`, `num` và `endpoint=True` trong [tài liệu `numpy.linspace`](https://numpy.org/doc/stable/reference/generated/numpy.linspace.html).

### 1.2. Từ một dãy tọa độ đến lưới X–Z

Khi X và Z dùng cùng miền và cùng số mẫu, mỗi đỉnh lấy hai giá trị từ cùng một dãy $p$. Chỉ số cột `x` chọn $p_x$, chỉ số hàng `z` chọn $p_z$. Ghép mọi cặp chỉ số tạo ra $N^2$ đỉnh.

| Hàng và cột | `x = 0` | `x = 1` | `x = 2` |
|---|---|---|---|
| `z = 0` | $(p_0,p_0)$ | $(p_1,p_0)$ | $(p_2,p_0)$ |
| `z = 1` | $(p_0,p_1)$ | $(p_1,p_1)$ | $(p_2,p_1)$ |
| `z = 2` | $(p_0,p_2)$ | $(p_1,p_2)$ | $(p_2,p_2)$ |

Trong bảng, mỗi ô ghi cặp $(X,Z)$. Đi ngang một hàng chỉ thay đổi X. Đi dọc một cột chỉ thay đổi Z. Độ võng $y$ và cách nối các đỉnh được xác định ở các bước riêng.

## 2. Vị trí của linspace trong mã hiện tại

Mốc đối chiếu là nhánh `research/blackhole-baseline` tại [commit `3c084b4`](https://github.com/quocthaile/black_hole/commit/3c084b4d742207d83c7bb2b874358c30854729d3). Các đoạn **hiện tại** trích từ mã nguồn ở commit này. Các đoạn **dự kiến** minh họa thay đổi chưa áp dụng vào repository.

| Tệp | Vai trò |
|---|---|
| [`src/baseline/black_hole.cpp`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/baseline/black_hole.cpp) | Giữ nguyên `BlackHole3D_baseline` làm mốc B0 |
| [`src/black_hole.cpp`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/black_hole.cpp) | Đề xuất sửa nhóm `#include` và phần lấy tọa độ trong `Engine::generateGrid()` của `BlackHole3D` |
| [`CMakeLists.txt`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/CMakeLists.txt) | Xác định hai target và chuẩn C++17 đang dùng |

### 2.1. Sơ đồ 1 · Dữ liệu lưới trong một frame

Đọc từ trên xuống. Khối **X–Z** đánh dấu vị trí cần thay đổi. Các mũi tên chỉ quan hệ dữ liệu. Trong `generateGrid()`, CPU tạo `vertices` trước, sau đó tạo `indices` rồi tải cả hai lên GPU.

```mermaid
flowchart TD
    A["generateGrid(objects)"] --> B["Duyệt z rồi x"]
    B --> C["X–Z · lấy worldX và worldZ"]
    A -->|gridSize| F["Tạo indices"]
    C --> D["Tính dist và cộng dồn y"]
    O["objects"] --> D
    D --> E["Ghi vertices"]
    E --> V["gridVBO"]
    F --> I["gridEBO"]
    V --> R["drawGrid(viewProj)"]
    I --> R
    P["main() · camera và phép chiếu"] -->|viewProj| R
    R --> S["glDrawElements · GL_LINES"]
    classDef changed fill:#fff1ca,stroke:#a46200,color:#432600,stroke-width:2px
    class C changed
```

**Trích `main()` trong [`src/black_hole.cpp`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/black_hole.cpp)**. Hai lời gọi dưới đây được giữ nguyên. `generateGrid(objects)` chuẩn bị dữ liệu đỉnh và chỉ số. `drawGrid(viewProj)` dùng dữ liệu đó để vẽ.

```cpp
engine.generateGrid(objects);
// 5) overlay the bent grid
glm::mat4 view = glm::lookAt(camera.position(), camera.target, glm::vec3(0, 1, 0));
glm::mat4 proj = glm::perspective(
    glm::radians(60.0f), float(engine.COMPUTE_WIDTH) / engine.COMPUTE_HEIGHT, 1e9f, 1e14f);
glm::mat4 viewProj = proj * view;
engine.drawGrid(viewProj);
```

### 2.2. B0 đặt gốc tọa độ ở đâu?

**Trích `Engine::generateGrid()` trong [`src/baseline/black_hole.cpp`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/baseline/black_hole.cpp)**

```cpp
const int gridSize = 25;
const float spacing = 1e10f;  // tweak this

vector<vec3> vertices;
vector<GLuint> indices;

for (int z = 0; z <= gridSize; ++z) {
    for (int x = 0; x <= gridSize; ++x) {
        float worldX = (x - gridSize / 2) * spacing;
        float worldZ = (z - gridSize / 2) * spacing;
```

`gridSize = 25` là số khoảng. Dấu `<=` cho phép mỗi chỉ số nhận 26 giá trị từ 0 đến 25. Cả hai toán hạng trong `gridSize / 2` đều là số nguyên nên kết quả là 12 theo [quy tắc chia nguyên của C++, `[expr.mul]`](https://eel.is/c++draft/expr.mul#4).

Đặt $n=\mathrm{gridSize}$, $s=\mathrm{spacing}$ và $k=\lfloor n/2\rfloor$. Hai đầu mút của B0 là $a=-ks$ và $b=(n-k)s$. Thay vào công thức linspace với $N=n+1$ cho ta

$$
\Delta=\frac{b-a}{N-1}=s,\qquad p_i=(i-k)s=(i-12)s.
$$

**B0 đã chia đều mỗi trục.** Với $s=10^{10}$ m, miền danh định là $[-12s,13s]$. Điểm gốc X–Z ứng với `x = z = 12`. Trung điểm của mỗi trục nằm giữa hai mẫu 12 và 13.

### 2.3. Phần tham khảo từ Gravity Sim

Trong [`gravity_sim` tại commit `e164eda`](https://github.com/quocthaile/gravity_sim/blob/e164eda01e164e8f09e015b9528729dac1919725/src/gravity_sim_3Dgrid_function.cpp), `CreateGridVertices()` tạo tọa độ và `DrawGrid()` vẽ lưới. Hai đoạn sau trích từ `CreateGridVertices(float size, int divisions)`.

```cpp
int numNodesPerSide = divisions + 1;
vertices.reserve(numNodesPerSide * numNodesPerSide * 3);

float step = size / divisions;
float halfSize = size / 2.0f;
```

```cpp
for (int zStep = 0; zStep <= divisions; ++zStep)
{
    float z = -halfSize + zStep * step;
    for (int xStep = 0; xStep <= divisions; ++xStep)
    {
        float x = -halfSize + xStep * step;
```

Thiết kế dùng quy tắc `divisions + 1` để đếm mẫu và giữ điểm bắt đầu của B0. Nếu dùng cả `-halfSize` với cùng chiều rộng $25s$, toàn bộ lưới sẽ dịch $-0{,}5s$ trên mỗi trục. Điều đó thay đổi khoảng cách từ đỉnh đến vật thể và có thể làm thay đổi độ võng.

| Chỉ số | 0 | 11 | 12 | 13 | 25 |
|---|---:|---:|---:|---:|---:|
| B0 và thiết kế dự kiến | $-12s$ | $-s$ | **$0$** | $s$ | $13s$ |
| Nếu dùng `-halfSize` | $-12{,}5s$ | $-1{,}5s$ | $-0{,}5s$ | $0{,}5s$ | $12{,}5s$ |

## 3. So sánh mã hiện tại và mã dự kiến

Các đoạn mã dưới đây trích phần liên quan của từng khối. Với mỗi cặp **Hiện tại** và **Dự kiến**, thay đúng khối đầu bằng khối sau, giữ nguyên phần còn lại của hàm hoặc tệp.

### 3.1. Sơ đồ 2 · Hai cách lấy tọa độ của cùng một đỉnh

Hai khung là hai phiên bản độc lập. Cả hai đều duyệt `z` ở vòng ngoài, `x` ở vòng trong. Phiên bản dự kiến dùng chung bảng hằng `gridAxis` cho cả hai trục.

```mermaid
flowchart TD
    subgraph Current["Hiện tại · tính tại mỗi đỉnh"]
        direction TB
        A["gridSize và spacing"] --> B["Nhận x và z"]
        B --> C["(x − 12) × spacing"]
        B --> D["(z − 12) × spacing"]
        C --> E["worldX và worldZ"]
        D --> E
    end
    subgraph Planned["Dự kiến · tra bảng hằng"]
        direction TB
        F["gridAxis · 26 tọa độ"] --> G["Nhận x và z"]
        G --> H["gridAxis[x]"]
        G --> I["gridAxis[z]"]
        H --> J["worldX và worldZ"]
        I --> J
    end
    classDef same fill:#e9f1fb,stroke:#34618d,color:#123657
    classDef proposed fill:#dff5eb,stroke:#26705b,color:#123b31
    class E,J same
    class F,H,I proposed
```

**Ví dụ tại đỉnh 325.** Với `x = 13` và `z = 12`, chỉ số đỉnh bằng $12\times26+13=325$.

| Biến | Hiện tại | Dự kiến | Kết quả |
|---|---|---|---|
| `worldX` | `(13 - 12) * spacing` | `gridAxis[13]` | `1e10f` |
| `worldZ` | `(12 - 12) * spacing` | `gridAxis[12]` | `0.0f` |

Khi một vật thể di chuyển, hai tọa độ này giữ nguyên. `generateGrid()` vẫn tính lại `y` từ `objects` ở mỗi frame.

### 3.2. Thêm thư viện cho bảng tọa độ

**Hiện tại** · Nhóm `#include` trong [`src/black_hole.cpp`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/black_hole.cpp)

```cpp
#include <algorithm>
#include <cstddef>
```

**Dự kiến** · Thêm `<array>` để dùng `std::array`

```cpp
#include <algorithm>
#include <array>
#include <cstddef>
```

### 3.3. Tạo bảng `gridAxis` ở đầu `Engine::generateGrid()`

**Hiện tại** · Trích đầu hàm `Engine::generateGrid()` trong [`src/black_hole.cpp`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/black_hole.cpp)

```cpp
void generateGrid(const std::vector<ObjectData> &objects)
{
    const int gridSize = 25;
    const float spacing = 1e10f; // tweak this

    std::vector<glm::vec3> vertices;
    std::vector<GLuint> indices;
```

**Dự kiến** · Giữ tên hàm, tên biến và giá trị hai hằng. Đặt bảng trước `vertices` và `indices`

```cpp
void generateGrid(const std::vector<ObjectData> &objects)
{
    constexpr int gridSize = 25;
    constexpr float spacing = 1e10f;

    // Preserve B0's integer anchor on both axes.
    static constexpr auto gridAxis = [] {
        std::array<float, gridSize + 1> axis{};
        for (int i = 0; i <= gridSize; ++i)
            axis[i] = (i - gridSize / 2) * spacing;
        return axis;
    }();

    std::vector<glm::vec3> vertices;
    std::vector<GLuint> indices;
```

Biểu thức `[] { ... }()` gọi một lambda ngay tại chỗ để tạo mảng. `static constexpr` cho phép dùng lại cùng một bảng hằng trong các lần gọi `generateGrid()`. `vertices` và `indices` vẫn được tạo lại theo từng frame.

**Lưu ý về `float`.** Trong số thực, $a+i\Delta$ và $(i-k)s$ tương đương. Khi dùng `float`, làm tròn hai đầu mút rồi tính lại bước có thể khiến mẫu ở chỉ số 12 khác 0. Biểu thức `(i - gridSize / 2) * spacing` giữ đúng thứ tự phép tính của B0. Tại `i = 12`, phép trừ nguyên cho giá trị 0 trước khi nhân.

### 3.4. Thay hai phép tính trong vòng lặp đỉnh

**Hiện tại** · Trích vòng lặp tạo đỉnh trong [`Engine::generateGrid()`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/black_hole.cpp)

```cpp
for (int z = 0; z <= gridSize; ++z)
{
    for (int x = 0; x <= gridSize; ++x)
    {
        float worldX = (x - gridSize / 2) * spacing;
        float worldZ = (z - gridSize / 2) * spacing;

        float y = 0.0f;
```

**Dự kiến** · Chỉ đổi vế phải của `worldX` và `worldZ`

```cpp
for (int z = 0; z <= gridSize; ++z)
{
    for (int x = 0; x <= gridSize; ++x)
    {
        float worldX = gridAxis[x];
        float worldZ = gridAxis[z];

        float y = 0.0f;
```

`float y = 0.0f;` đánh dấu điểm kết thúc phần thay đổi. Mọi phép tính từ đây đến hết hàm được giữ nguyên.

## 4. Ràng buộc bảo toàn lưới B0

### 4.1. Giữ nguyên độ võng của từng đỉnh

**Trích [`Engine::generateGrid()`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/black_hole.cpp) trong vòng lặp `for (const auto &obj : objects)`**

```cpp
double r_s = 2.0 * G * mass / (c * c);
double dx = worldX - objPos.x;
double dz = worldZ - objPos.z;
double dist = std::sqrt(dx * dx + dz * dz);
```

Giữ nguyên điều kiện `dist > r_s`, cả hai nhánh tính `y`, thứ tự ép kiểu và thứ tự duyệt `objects`. Phép trừ `3e10f` vẫn thực hiện cho **từng vật thể**. Sau vòng lặp, giữ nguyên lệnh `vertices.emplace_back(worldX, y, worldZ);`.

### 4.2. Giữ nguyên kết nối và biên lưới

**Trích phần tạo `indices` trong [`Engine::generateGrid()`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/src/black_hole.cpp)**

```cpp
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

**Sơ đồ 3 · Hai đoạn thẳng được tạo tại `x = z = 12`**

Mỗi khung ghi chỉ số đỉnh và tọa độ $(X,Z)$. Chiều tăng của `x` hướng sang phải, chiều tăng của `z` hướng xuống theo thứ tự duyệt mảng.

$
\begin{array}{ccc}
\boxed{\mathbf{324}\;(0,0)} & \xrightarrow{\;+X\;} & \boxed{\mathbf{325}\;(s,0)} \\
\downarrow\;{+Z} & & \\
\boxed{\mathbf{350}\;(0,s)} & & \boxed{\mathbf{351}\;(s,s)}
\end{array}
$

Tại `i = 324`, vòng lặp ghi `[324, 325, 324, 350]`. `GL_LINES` ghép lần lượt hai cặp `324 → 325` và `324 → 350`. Đỉnh 351 xuất hiện trong các lần lặp tiếp theo.

Giữ dấu `<` trong hai vòng lặp tạo `indices`. B0 không tạo cạnh ngang trên hàng `z = 25` hoặc cạnh dọc trên cột `x = 25`. Đỉnh 675 vẫn có trong `vertices` và không được tham chiếu bởi `indices`.

### 4.3. Điều kiện nghiệm thu

So sánh với cùng `objects`, thứ tự vật thể, camera, `viewProj`, viewport, cấu hình biên dịch và môi trường OpenGL. Kiểm tra cả cảnh tĩnh, cảnh đổi vị trí và cảnh đổi khối lượng vật thể.

| Đối tượng | Điều kiện phải khớp B0 |
|---|---|
| Tọa độ X–Z | 25 khoảng, 26 mẫu mỗi trục. So sánh từng giá trị `float`. Đỉnh 324 giữ `worldX = worldZ = 0` |
| `vertices` | 676 đỉnh đúng thứ tự `i = 26*z + x`. Từng bộ `(worldX, y, worldZ)` phải trùng nhau |
| `indices` | Đúng 2 500 chỉ số theo cùng thứ tự, tạo 1 250 đoạn `GL_LINES` |
| Dữ liệu trên GPU | Giữ `gridVAO`, `gridVBO`, `gridEBO`, định dạng thuộc tính đỉnh và các lệnh `glBufferData` |
| Lượt vẽ lưới | Giữ [`grid.vert`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/shaders/grid.vert), [`grid.frag`](https://github.com/quocthaile/black_hole/blob/3c084b4d742207d83c7bb2b874358c30854729d3/shaders/grid.frag), `GL_BLEND`, `GL_DEPTH_TEST` và `glDrawElements(GL_LINES, gridIndexCount, GL_UNSIGNED_INT, 0);`. Ảnh của riêng lượt vẽ lưới phải trùng B0 |

Đối chiếu cả dữ liệu và ảnh. Một đỉnh khuất hoặc nằm ngoài khung nhìn vẫn có thể sai tọa độ dù ảnh hiển thị giống nhau.
