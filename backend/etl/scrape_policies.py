"""Rebuild original TechZone demo policies adapted from public retailer guidance."""

import argparse
import json
import logging
from pathlib import Path

from .clean_products import PROJECT_ROOT

logger = logging.getLogger(__name__)
EFFECTIVE_DATE = "2026-11-26"
VERSION = "1.0"

POLICIES = json.loads(r'''
[
  [
    "doi-tra",
    "doi_tra",
    "Chính sách đổi trả TechZone",
    "https://cellphones.com.vn/huong-dan-huy-giao-dich-doi-tra",
    [
      [
        "1. Phạm vi",
        "Áp dụng cho điện thoại và laptop mới trong dữ liệu mô phỏng TechZone. Tính thời hạn từ ngày giao hàng thành công. Đơn chưa giao, đã hủy hoặc đã hoàn không đủ điều kiện nhận thêm một khoản hoàn."
      ],
      [
        "2. Thời hạn đổi trả",
        "Khách gửi yêu cầu trong 30 ngày lịch tính từ ngày nhận máy, bao gồm ngày thứ 30. Qua ngày thứ 30, yêu cầu hoàn trả theo chính sách tiêu chuẩn có giá trị hoàn dự kiến 0 đồng."
      ],
      [
        "2.1 Các mức hoàn dự kiến",
        [
          [
            "Lý do đổi trả",
            "Điều kiện",
            "Mức hoàn"
          ],
          [
            "Lỗi nhà sản xuất",
            "Trong 30 ngày, kỹ thuật xác nhận",
            "100% giá trị sản phẩm đã thanh toán"
          ],
          [
            "Đổi ý",
            "Trong 30 ngày, đủ hộp và phụ kiện",
            "80% giá trị sản phẩm đã thanh toán"
          ],
          [
            "Hư do người dùng",
            "Rơi vỡ, vào nước hoặc can thiệp trái phép",
            "0%"
          ]
        ]
      ],
      [
        "2.2 Phí và ngoại lệ",
        "Phí giao hàng và phí chuyển đổi trả góp được loại khỏi ước tính. Thiếu phụ kiện hoặc tình trạng chưa xác minh cần nhân viên xem xét. Trợ lý chỉ tính dự kiến, nhân viên xác nhận trước khi hoàn."
      ],
      [
        "3. Nộp yêu cầu",
        "Chuẩn bị mã đơn, máy, hóa đơn và phụ kiện. Gửi yêu cầu cho nhân viên để kiểm tra tình trạng. Với đơn trả qua ngân hàng, thời gian xử lý dự kiến 7 ngày làm việc kể từ khi duyệt."
      ]
    ]
  ],
  [
    "bao-hanh",
    "bao_hanh",
    "Chính sách bảo hành TechZone",
    "https://cellphones.com.vn/quy-che-hoat-dong-ung-dung-cellphones/chinh-sach-bao-hanh",
    [
      [
        "1. Thời hạn bảo hành tiêu chuẩn",
        "Điện thoại và laptop mới được bảo hành kỹ thuật 365 ngày kể từ ngày giao hàng thành công. Ngày thứ 365 còn trong hạn. Đơn chưa giao chưa có mốc tính."
      ],
      [
        "2. Hạng mục và ngoại lệ",
        [
          [
            "Tình trạng",
            "Xử lý"
          ],
          [
            "Lỗi kỹ thuật tự phát",
            "Kiểm tra điều kiện bảo hành"
          ],
          [
            "Rơi vỡ hoặc vào nước",
            "Ngoài bảo hành tiêu chuẩn"
          ],
          [
            "Tự sửa, thay tem hoặc can thiệp trái phép",
            "Chuyển kỹ thuật đánh giá riêng"
          ]
        ]
      ],
      [
        "2.1 Tiếp nhận máy",
        "Cần hóa đơn hoặc mã đơn. Sao lưu dữ liệu và đăng xuất tài khoản trước khi bàn giao. TechZone cần kiểm tra kỹ thuật để kết luận nguyên nhân và không hứa thời gian sửa trước khi kiểm tra."
      ],
      [
        "3. Đơn đã hoàn hoặc hủy",
        "Đơn đã hoàn trả hoặc đã hủy không còn quyền bảo hành theo mã đơn. Gói mở rộng cần kiểm tra hợp đồng riêng với nhân viên."
      ]
    ]
  ],
  [
    "tra-gop",
    "tra_gop",
    "Chính sách trả góp TechZone",
    "https://cellphones.com.vn/tra-gop",
    [
      [
        "1. Kênh trả góp",
        "Trả góp qua thẻ tín dụng hoặc đối tác tài chính. Hạn mức, lãi suất và phí chuyển đổi được hiển thị trước khi khách xác nhận."
      ],
      [
        "2. Kỳ hạn tiêu chuẩn",
        [
          [
            "Kênh",
            "Kỳ hạn"
          ],
          [
            "Thẻ tín dụng",
            "3, 6 hoặc 12 tháng"
          ],
          [
            "Đối tác tài chính",
            "6 hoặc 12 tháng, tùy phê duyệt"
          ]
        ]
      ],
      [
        "2.1 Điều kiện hồ sơ",
        "Đối tác có thể yêu cầu khách từ đủ 18 tuổi và giấy tờ xác minh. Khách chỉ cung cấp giấy tờ trên kênh đăng ký chính thức. Hồ sơ có thể bị từ chối nếu thông tin không khớp."
      ],
      [
        "3. Ưu đãi và ngoại lệ",
        "Lãi suất 0% chỉ áp dụng khi thể lệ ghi rõ ngân hàng, kỳ hạn và sản phẩm phù hợp. Phí chuyển đổi hoặc phí tất toán sớm có thể phát sinh theo đối tác."
      ]
    ]
  ],
  [
    "van-chuyen",
    "van_chuyen",
    "Chính sách vận chuyển TechZone",
    "https://cellphones.com.vn/chinh-sach-giao-hang",
    [
      [
        "1. Phạm vi giao hàng",
        "TechZone giao điện thoại và laptop tiêu chuẩn tới địa chỉ đủ thông tin. Thời gian tính từ khi xác nhận đơn."
      ],
      [
        "2. Thời gian dự kiến",
        [
          [
            "Khu vực",
            "Thời gian dự kiến"
          ],
          [
            "Nội thành",
            "1–2 ngày làm việc"
          ],
          [
            "Tỉnh khác",
            "3–5 ngày làm việc"
          ],
          [
            "Địa chỉ vùng xa",
            "Nhân viên kiểm tra với đơn vị vận chuyển"
          ]
        ]
      ],
      [
        "2.1 Bao bì bất thường",
        "Nếu hộp rách, ướt, móp nặng hoặc tem niêm phong bị mở, khách có thể từ chối nhận và báo nhân viên. Khách có thể chụp tình trạng bao bì để đối chiếu."
      ],
      [
        "3. Phí và chậm giao",
        "Phí hiện tại bước xác nhận đơn. Thời tiết, ngày lễ và địa chỉ khó tiếp cận có thể làm thay đổi thời gian. Sau khi bàn giao vận chuyển, thay đổi địa chỉ cần nhân viên hỗ trợ."
      ]
    ]
  ],
  [
    "khuyen-mai",
    "khuyen_mai",
    "Chính sách khuyến mãi TechZone",
    "https://cellphones.com.vn/uu-dai-sinh-vien-hoc-sinh",
    [
      [
        "1. Áp dụng ưu đãi",
        "Mỗi ưu đãi có thời gian, sản phẩm, số lượt và nhóm khách áp dụng theo thể lệ. Kiểm tra giá sau ưu đãi trước khi thanh toán."
      ],
      [
        "2. Điều kiện sử dụng",
        [
          [
            "Loại ưu đãi",
            "Điều kiện"
          ],
          [
            "Mã giảm giá",
            "Một mã trên một đơn theo mặc định"
          ],
          [
            "Ưu đãi học sinh, sinh viên",
            "Cần thẻ học sinh, thẻ sinh viên hoặc giấy xác nhận còn hiệu lực"
          ],
          [
            "Quà tặng",
            "Tùy tình trạng quà tại thời điểm chốt đơn"
          ]
        ]
      ],
      [
        "2.1 Mã giảm giá hết hạn",
        "Mã hết hạn, quá lượt dùng hoặc không đúng sản phẩm bị từ chối. Ưu đãi không cộng dồn trừ khi thể lệ cho phép."
      ],
      [
        "3. Đơn được hoàn",
        "Giá trị hoàn dự kiến tính trên số tiền đã thanh toán cho hàng. Mã ưu đãi dùng lại tùy điều kiện của chương trình và thường cần nhân viên xác nhận."
      ]
    ]
  ],
  [
    "thanh-toan",
    "thanh_toan",
    "Chính sách thanh toán TechZone",
    "https://cellphones.com.vn/huong-dan-mua-hang-online",
    [
      [
        "1. Phương thức thanh toán",
        [
          [
            "Phương thức",
            "Cách tiến hành"
          ],
          [
            "COD",
            "Trả khi nhận đơn đủ điều kiện"
          ],
          [
            "VietQR",
            "Quét mã hiển thị ở trang xác nhận"
          ],
          [
            "Thẻ trực tuyến",
            "Thanh toán qua cổng hiển thị ở bước đặt hàng"
          ]
        ]
      ],
      [
        "2. Giao dịch đang chờ",
        "Nếu đã bị trừ tiền nhưng đơn còn chờ, lưu mã giao dịch và báo nhân viên kiểm tra. Tránh bấm thanh toán lại hoặc chuyển khoản lần hai khi chưa đối soát."
      ],
      [
        "2.1 An toàn khi thanh toán",
        "Chỉ thực hiện theo mã hoặc cổng hiển thị tại trang xác nhận. Không gửi OTP, CVV, mật khẩu hay ảnh hai mặt thẻ qua chat."
      ],
      [
        "3. Ngoại lệ",
        "COD có thể bị giới hạn theo khu vực hoặc giá trị đơn. Nếu cổng trả về lỗi, kiểm tra trạng thái giao dịch trước khi đổi phương thức."
      ]
    ]
  ],
  [
    "bao-mat",
    "bao_mat",
    "Chính sách bảo mật TechZone",
    "https://cellphones.com.vn/quy-che-hoat-dong-ung-dung-cellphones/chinh-sach-bao-mat",
    [
      [
        "1. Dữ liệu dùng khi hỗ trợ",
        [
          [
            "Mục đích",
            "Thông tin"
          ],
          [
            "Xác minh đơn",
            "Mã đơn và bốn số cuối của số điện thoại"
          ],
          [
            "Tìm trạng thái đơn",
            "Chỉ cung cấp tình trạng sau xác minh"
          ],
          [
            "Liên hệ hỗ trợ",
            "Nội dung yêu cầu do khách cung cấp"
          ]
        ]
      ],
      [
        "2. Dữ liệu nhạy cảm",
        "Không gửi đầy đủ số điện thoại, số thẻ, CVV, OTP hay mật khẩu trong chat. Bốn số cuối chỉ dùng xác minh đơn, cần nhập lại ở lượt tra cứu mới."
      ],
      [
        "2.1 Yêu cầu xem, sửa hoặc xóa dữ liệu",
        "Nhân viên xác minh người yêu cầu trước khi tiếp nhận sửa hoặc xóa dữ liệu. Hồ sơ giao dịch có thể phải lưu tiếp khi có nghĩa vụ lưu giữ."
      ],
      [
        "3. Ngoại lệ xác minh",
        "Nếu không nhớ bốn số cuối hoặc dùng số khác khi đặt hàng, nhân viên sẽ hỗ trợ qua quy trình xác minh riêng."
      ]
    ]
  ],
  [
    "faq",
    "faq",
    "Hỏi đáp thường gặp TechZone",
    "https://cellphones.com.vn/huong-dan-mua-hang-online",
    [
      [
        "1. Thao tác phổ biến",
        [
          [
            "Câu hỏi",
            "Cách xử lý"
          ],
          [
            "Theo dõi đơn",
            "Nhập mã đơn và bốn số cuối điện thoại"
          ],
          [
            "Lấy hóa đơn",
            "Liên hệ nhân viên, cung cấp mã đơn sau xác minh"
          ],
          [
            "Đổi địa chỉ",
            "Yêu cầu trước khi bàn giao vận chuyển"
          ]
        ]
      ],
      [
        "2. Gặp nhân viên",
        "Có thể yêu cầu gặp nhân viên ngay trong chat. TechZone sẽ lập ticket hỗ trợ và hiển thị mã yêu cầu."
      ],
      [
        "2.1 Hủy và sửa đơn",
        "Đơn đang chờ xác nhận có thể đề nghị hủy. Nếu đơn đã bàn giao vận chuyển, nhân viên cần kiểm tra. Với đơn đã giao, áp dụng chính sách đổi trả."
      ],
      [
        "3. Phạm vi hỗ trợ",
        "Trợ lý hỗ trợ các chủ đề mua hàng và chính sách TechZone. Các trường hợp tranh chấp, giá đặc biệt hoặc thiếu căn cứ cần nhân viên kiểm tra."
      ]
    ]
  ]
]
''')


def write_policies(data_dir: Path) -> list[dict]:
    """Write original DOCX documents and their provenance manifest."""
    from docx import Document

    raw_path = data_dir / "raw" / "policies"
    raw_path.mkdir(parents=True, exist_ok=True)
    metadata = []
    for slug, category, title, source, sections in POLICIES:
        path = raw_path / f"{slug}.docx"
        document = Document()
        document.add_heading(title, 0)
        document.add_paragraph(f"Phiên bản {VERSION} · Hiệu lực {EFFECTIVE_DATE}")
        document.add_paragraph("Tài liệu mô phỏng dành cho dự án TechZone.")
        for heading, content in sections:
            document.add_heading(heading, 2 if heading.split(" ")[0].count(".") > 0 and not heading.split(" ")[0].endswith(".") else 1)
            if isinstance(content, str):
                document.add_paragraph(content)
                continue
            table = document.add_table(rows=0, cols=len(content[0]))
            table.style = "Light Shading Accent 1"
            for values in content:
                for cell, value in zip(table.add_row().cells, values):
                    cell.text = value
        document.add_paragraph(f"Tham khảo công khai: {source}")
        document.save(path)
        metadata.append({
            "doc_id": slug, "title": title, "category": category, "version": VERSION,
            "effective_date": EFFECTIVE_DATE, "source": source,
            "file": path.relative_to(data_dir).as_posix(),
        })
    (data_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    logger.info("Đã xuất %d tài liệu DOCX tại %s", len(metadata), raw_path)
    return metadata


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Tạo bộ chính sách mô phỏng TechZone từ bản biên soạn.")
    parser.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "data")
    args = parser.parse_args()
    write_policies(args.data_dir)


if __name__ == "__main__":
    main()
