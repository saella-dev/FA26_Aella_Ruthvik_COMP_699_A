from io import BytesIO
from PIL import Image
from app.reconstruction import compose


def test_composite_dimensions(tmp_path):
    a, b = tmp_path/'a.png', tmp_path/'b.png'
    Image.new('RGB',(80,80),'white').save(a)
    Image.new('RGB',(80,80),'black').save(b)
    result = Image.open(BytesIO(compose(a,b,80,0,0)))
    assert result.size == (160,80)
    assert result.getpixel((100,20)) == (0,0,0,255)
