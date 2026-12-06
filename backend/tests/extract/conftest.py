import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

_VERA = Path(__import__("reportlab").__file__).parent / "fonts" / "Vera.ttf"


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "ocr: needs tesseract and ghostscript")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if shutil.which("tesseract") and shutil.which("gs"):
        return
    skip = pytest.mark.skip(reason="tesseract/ghostscript not installed")
    for item in items:
        if "ocr" in item.keywords:
            item.add_marker(skip)


def write_pdf(
    path: Path,
    pages: list[list[str]],
    *,
    font: str = "Helvetica",
    size: int = 11,
    encrypt: str | None = None,
) -> Path:
    from reportlab.lib.pdfencrypt import StandardEncryption

    c = canvas.Canvas(
        str(path),
        pagesize=A4,
        encrypt=StandardEncryption(encrypt, canPrint=0) if encrypt else None,
    )
    for lines in pages:
        y = 800
        for line in lines:
            c.setFont(font, size + 5 if line.isupper() else size)
            c.drawString(50, y, line)
            y -= 22
        c.showPage()
    c.save()
    return path


@pytest.fixture
def motor_pdf(tmp_path: Path) -> Path:
    return write_pdf(
        tmp_path / "motor.pdf",
        [
            [
                "QUILLFEATHER MOTOR INSURANCE",
                "Your private car insurance schedule",
                "Insurer: Quillfeather Motor Insurance Ltd",
                "Policy No. QM-7731-20",
                "Vehicle: Ford Fiesta 1.0 (AB12 CDE)",
                "Period of insurance: 01/02/2026 to 31/01/2027",
                "Total annual premium (inc. IPT): £432.10",
                "Pay monthly: 12 monthly instalments of £36.01",
                "Compulsory excess £250",
                "Voluntary excess £100",
            ]
        ],
    )


@pytest.fixture
def home_pdf(tmp_path: Path) -> Path:
    return write_pdf(
        tmp_path / "home.pdf",
        [
            [
                "Buildings and Contents Insurance - Policy Schedule",
                "Underwritten by Tarnbrook Home Assurance Limited",
                "Policy reference: HB88-2201-X",
                "Property address: 14 Elm Row, Fakeville, ZZ1 2AB",
                "Start date: 3 March 2026",
                "Renewal date: 3 March 2027",
                "Annual premium: £1,234.50",
                "Total excess: £350",
            ]
        ],
        font="Times-Roman",
        size=12,
    )


@pytest.fixture
def pet_pdf(tmp_path: Path) -> Path:
    return write_pdf(
        tmp_path / "pet.pdf",
        [
            [
                "Pawprint Pet Insurance",
                "Insurer: Pawprint Mutual",
                "Policy number: PP5521907",
                "Pet name: Biscuit",
                "Breed: Labrador (dog)",
                "Cover starts 15.06.26",
                "Renewal 14.06.27",
                "Premium £ 12.50 per month",
                "Excess £ 75",
            ]
        ],
        font="Courier",
        size=10,
    )


@pytest.fixture
def travel_pdf(tmp_path: Path) -> Path:
    """Multi-page: details on page 1, money on page 2, label and value on separate lines."""
    return write_pdf(
        tmp_path / "travel.pdf",
        [
            [
                "ANNUAL TRAVEL INSURANCE CERTIFICATE",
                "Insurer",
                "Northgate Travel Underwriters Ltd",
                "Policy number",
                "NT-2026-0091",
                "Policy period: 10 January 2026 - 09 January 2027",
            ],
            [
                "Premium summary",
                "Total premium payable: £89.00",
                "Excess: £50",
            ],
        ],
    )


@pytest.fixture
def sparse_pdf(tmp_path: Path) -> Path:
    return write_pdf(
        tmp_path / "sparse.pdf",
        [
            [
                "Thank you for your recent enquiry about protecting your devices and",
                "other belongings. Your quote is below. Premium £9.99",
                "Arranged through Hollowmere Insurance Services",
                "Please contact us to discuss your needs in more detail today.",
            ]
        ],
    )


@pytest.fixture
def life_term_pdf(tmp_path: Path) -> Path:
    """UK term-life schedule layout with invented values."""
    return write_pdf(
        tmp_path / "life.pdf",
        [
            [
                "Your Larkfield Personal Protection",
                "Policy Schedule",
                "This schedule provides you with a summary of the cover provided by your policy.",
                "along with the Confirmation of Terms, records the terms of",
                "your contract with us.",
                "Your policy number LF00765432B",
                "Policyholder Mr Alex Example",
                "Start date 15 March 2024",
                "Policy term 25 Years",
                "End date 14 March 2049",
                "£23.40",
                "Total monthly premium",
                "This includes a £2.10 discount for taking more than one",
                "policy with us.",
                "Premium type Guaranteed",
                "Who the policy covers",
                "Name Mr Alex Example",
                "Date of birth 12 July 1985",
                "Occupation Teacher",
                "Main cover provided",
                "Level Life Cover",
                "Cover provided",
                "£185,000.00",
                "Sum assured",
            ],
            [
                "We'll pay the sum assured if you die during the policy term.",
                "Monthly premium for",
                "£25.50",
                "your main cover",
                "Premium type Guaranteed",
                "Larkfield Assurance Ltd, authorised by the Prudential Regulation Authority and",
                "regulated by the Financial Conduct Authority.",
                "Registered in England and Wales under company number 07654321.",
            ],
        ],
        size=10,
    )


@pytest.fixture
def scanned_pdf(tmp_path: Path) -> Path:
    """Image-only PDF: no text layer."""
    lines = [
        "MOTOR INSURANCE SCHEDULE",
        "Insurer: Zephyrline Motor Insurance Ltd",
        "Policy number: ZL481516",
        "Vehicle: Vauxhall Corsa",
        "Period of insurance: 05/04/2026 to 04/04/2027",
        "Total annual premium: GBP 612.40",
        "Total annual premium: £612.40",
        "Excess: £300",
    ]
    img = Image.new("L", (1700, 1000), 255)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(_VERA), 44)
    for i, line in enumerate(lines):
        draw.text((60, 60 + i * 100), line, fill=0, font=font)
    path = tmp_path / "scanned.pdf"
    img.convert("RGB").save(path, "PDF", resolution=200)
    return path


@pytest.fixture
def encrypted_pdf(tmp_path: Path) -> Path:
    return write_pdf(tmp_path / "enc.pdf", [["Policy number: AB1234"]], encrypt="s3cret")


@pytest.fixture
def not_a_pdf(tmp_path: Path) -> Path:
    p = tmp_path / "fake.pdf"
    p.write_text("this is just text, not a PDF")
    return p
