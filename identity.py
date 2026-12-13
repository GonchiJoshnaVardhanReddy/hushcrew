"""The ship's seal, drawn from the same palette as the mainsail."""
from models import G,C
def seal(size=128):
    img=G.QImage(size,size,G.QImage.Format_ARGB32_Premultiplied)
    img.fill(C.Qt.transparent)
    p=G.QPainter(img)
    try:
        p.setRenderHint(G.QPainter.Antialiasing)
        p.scale(size/100,size/100)
        p.setPen(C.Qt.NoPen)
        p.setBrush(G.QColor("#ff805e"));p.drawRoundedRect(C.QRectF(1,1,98,98),27,27)
        p.setBrush(G.QColor("#191925"))
        p.drawEllipse(C.QRectF(19,25,62,48))
        p.drawRoundedRect(C.QRectF(32,56,36,26),8,8)
        p.drawPolygon(G.QPolygonF([C.QPointF(x,y) for x,y in [(18,28),(12,14),(40,29),(59,29),(88,14),(81,46),(22,46)]]))
        p.setBrush(G.QColor("#ff9769"))
        p.drawEllipse(C.QRectF(30,42,14,17));p.drawEllipse(C.QRectF(56,42,14,17))
        p.drawPolygon(G.QPolygonF([C.QPointF(x,y) for x,y in [(50,57),(44,66),(56,66)]]))
        for x in (42,54):p.drawRect(C.QRectF(x,72,4,14))
    finally:p.end()
    return img
if __name__=="__main__":
    seal(256).save("static/hushcrew.png")
    seal(1024).save("distribution/master.png")
