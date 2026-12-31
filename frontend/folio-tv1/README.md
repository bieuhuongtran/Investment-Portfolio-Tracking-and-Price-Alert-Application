# Folio · TV1 Portfolio · AWS Academy

Giao diện chạy cục bộ trên Windows, gọi Cognito và API Gateway dev tại us-east-1 qua Python 3.12. Dùng đúng stack TV1-Portfolio-Week4. Không cần Node, pip, SAM build hoặc thay đổi CORS. Không dùng dữ liệu mẫu.

## Chạy lần đầu

Mở thư mục frontend/folio-tv1. Trong cửa sổ PowerShell đã chạy check_pnl.py thành công ở bước Cognito, chuyển vào thư mục này rồi chạy:

    py -3.12 server.py

Nếu cổng 5174 đã được dùng, máy chủ chọn cổng khác. Mở đúng URL trong cửa sổ vừa chạy. Giữ cửa sổ PowerShell mở. Đăng nhập bằng portfolio-demo và mật khẩu Cognito. Kết thúc bằng Đăng xuất, sau đó Ctrl+C. Đừng mở index.html trực tiếp.

Nếu không dùng cửa sổ PowerShell cũ, nhấp đúp start.cmd. Khi chưa có biến TEST_CLIENT_ID, chương trình dùng AWS CLI tìm app client TV1-PortfolioSmokeTest trong TV1-PortfolioUsers. Cần phiên AWS CLI còn hiệu lực cho thao tác tìm kiếm. Nếu thiếu quyền liệt kê hoặc có nhiều client trùng tên, mở Cognito, chọn đúng app client SmokeTest và sao chép Client ID công khai. Tại PowerShell trong thư mục demo, chạy:

    $env:TEST_CLIENT_ID = Read-Host 'Client ID cua TV1-PortfolioSmokeTest'
    py -3.12 server.py

Không nhập Client Secret hoặc access key. Tránh ghi hình khi nhập mật khẩu. Token chỉ được giao diện giữ trong bộ nhớ trang. Đăng xuất xóa phiên cục bộ bằng cách tải lại trang. Đóng cửa sổ khi kết thúc. Không mở cổng ra mạng ngoài.

## Kịch bản quay 90 giây

1. Giới thiệu Trần Biểu Hương, 24110234, TV1. Đăng nhập bằng Cognito.
2. Chọn Huong Investment Portfolio. Đối chiếu số dư 8.998 USD, 6 AAPL, giá vốn 200,10 USD và hai giao dịch đã ghi. Biểu đồ phân bổ dùng giá vốn và tiền mặt.
3. Nếu gặp HTTP 503 stale, giải thích tài sản vẫn lưu trong DynamoDB và hệ thống từ chối giá cũ. Nhờ TV2 kiểm tra lần chạy PriceCollector gần nhất và fetched_at của stock:AAPL. Bấm Tải lại sau khi có dữ liệu mới. Chỉ báo cáo P&L khi thấy HTTP 200 ở phần định giá.
4. Muốn quay thao tác ghi mới, tạo danh mục demo riêng với vốn 10.000 USD, kiểm tra đúng tên rồi mua 10 AAPL giá 200 phí 1, bán 4 giá 250 phí 1. Mỗi lần xác nhận ghi dữ liệu thật vào DynamoDB dev. Không có giao dịch trên sàn. Không lặp lại trên danh mục cũ. Khi mạng gián đoạn, kiểm tra lịch sử trước khi thử lại.
5. Mở tab Snapshot để xem lịch sử có sẵn. Lịch tự động hiện tắt theo cấu hình lab. Có thể kết thúc bằng CloudWatch và hai bảng DynamoDB. Che thông tin cá nhân trước khi chia sẻ.

## Kiểm tra và giới hạn

API đích nằm trong server.py. Giao diện gọi GET /portfolios, GET /portfolios/{id}/transactions, GET /portfolios/{id}/pnl, GET /portfolios/{id}/performance, POST /portfolios và POST /transactions. Chỉ demo USD với mã danh mục gồm chữ, số, dấu gạch ngang hoặc gạch dưới. Tổng giá trị hiển thị cộng tiền mặt với giá trị tài sản do API trả về. Thị giá mỗi đơn vị suy ra từ giá trị thị trường chia cho số lượng và làm tròn khi hiển thị.

Đã kiểm tra logic JavaScript với DOM giả lập và máy chủ Python cục bộ nối tới phản hồi AWS mô phỏng. Cần xác nhận trên trình duyệt Windows và môi trường AWS thật trước khi quay. Không đóng gói thông tin đăng nhập.
