"""Original, cached instrument-glass and bezel rendering for the meter cards.

This is purely presentation: no device values enter the background renderer.
"""
import math
from PIL import Image, ImageDraw, ImageChops
from meter_appearance import mix

BACKGROUND = "#0F0F1A"


def render_surface(width, height, face, accent, artwork=None):
    """Return an antialiased rounded instrument enclosure.

    A layered brushed-metal lip, shadowed inner rim, softly lit face and
    curved glass reflection create depth. Artwork remains inside the glass.
    """
    w, h = max(40, int(width)), max(65, int(height))
    scale = 2
    W, H = w * scale, h * scale
    im = Image.new("RGB", (W, H), BACKGROUND)
    draw = ImageDraw.Draw(im)
    radius = min(16, w//8, h//8)

    def bounds(inset=0, shift=0):
        return (inset*scale, (inset+shift)*scale,
                (w-inset-1)*scale, (h-inset-1+shift)*scale)

    def rounded_mask(inset, r):
        mask = Image.new("L", (W,H))
        ImageDraw.Draw(mask).rounded_rectangle(bounds(inset), radius=max(2,r)*scale, fill=255)
        return mask

    def grad(stops):
        # Vertical gradient, interpolated in RGB, only calculated on resize or
        # appearance changes rather than on each telemetry reading.
        strip = Image.new("RGB",(1,H))
        colors = []
        for y in range(H):
            pos = y/max(1,H-1)
            for (a,ca),(b,cb) in zip(stops,stops[1:]):
                if pos <= b:
                    c=mix(ca,cb,min(1,max(0,(pos-a)/(b-a))))
                    break
            else:
                c=stops[-1][1]
            colors.append(tuple(int(c[i:i+2],16) for i in (1,3,5)))
        strip.putdata(colors)
        return strip.resize((W,H))

    # Cast shadow, metallic bezel and dark gasket.
    draw.rounded_rectangle(bounds(3,2), radius=radius*scale, fill="#080B12")
    metal = grad([(0,"#74899B"),(.09,"#3D5466"),(.27,"#243747"),
                  (.72,"#172332"),(.94,"#32495D"),(1,"#5C7287")])
    im.paste(metal,mask=rounded_mask(2,radius))
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle(bounds(5),radius=(radius-2)*scale,fill="#09121C")
    # Custom colour and image are both respected inside the material.
    glass = grad([(0,mix(face,"#D0E9FC",.14)),(.28,mix(face,"#7394AF",.08)),
                  (.57,face),(.86,mix(face,"#050A12",.18)),(1,mix(face,"#050A12",.28))])
    if artwork is not None:
        art=artwork.convert("RGB").resize((W,H),Image.Resampling.LANCZOS)
        glass=Image.blend(art,glass,.23)
    # Curved upper reflection creates a gentle domed-glass appearance,
    # without covering the scale text or actual needle.
    reflection = Image.new("L",(W,H))
    rd = ImageDraw.Draw(reflection)
    rd.ellipse((-W*.23,-H*.59,W*1.17,H*.53),fill=20)
    reflection=ImageChops.multiply(reflection,rounded_mask(7,radius-4))
    glass=Image.composite(Image.new("RGB",(W,H),"#DAF3FF"),glass,reflection)
    im.paste(glass,mask=rounded_mask(7,radius-4))
    draw=ImageDraw.Draw(im)
    # A restrained accent lip, solid readout recess and restrained bottom ridge.
    draw.line((20*scale,7*scale,(w-21)*scale,7*scale),
              fill=mix(face,accent,.73),width=scale)
    draw.rounded_rectangle((13*scale,(h-33)*scale,(w-14)*scale,(h-10)*scale),
                           radius=6*scale,fill="#080F19",outline="#496176",width=scale)
    draw.line((19*scale,(h-12)*scale,(w-20)*scale,(h-12)*scale),
              fill="#233747",width=scale)
    return im.resize((width,height),Image.Resampling.LANCZOS)


def dial_point(dial, fraction, scale=1):
    """Shared geometry for the scale, live needle and peak marker."""
    cx, cy, rx, ry = dial
    angle = math.radians(156 - 132*fraction)
    return cx + math.cos(angle)*rx*scale, cy - math.sin(angle)*ry*scale


def draw_scale(image, dial, ticks, face, accent, ink, muted):
    """Bake the scale into the cached background, including antialiased ticks."""
    from PIL import ImageFont
    cx, cy, rx, ry = dial
    wide = rx > ry
    try:
        font = ImageFont.truetype("segoeui.ttf", 26 if wide and ry >= 90 else 22)
    except OSError:
        font = ImageFont.load_default(size=21)
    # Scale only the dial area, leaving the rest of the glass untouched.
    l, t = int(cx - rx - 6), int(cy - ry - 6)
    bounds = (l, t, int(cx + rx + 7), int(cy + 3))
    area = image.crop(bounds)
    layer = area.resize((area.width*2, area.height*2), Image.Resampling.BILINEAR)
    pen = ImageDraw.Draw(layer)
    def point(f, scale):
        x, y = dial_point(dial, f, scale)
        return round(2*(x-l)), round(2*(y-t))
    box = tuple(round(2*v) for v in (cx-l-rx, cy-t-ry, cx-l+rx, cy-t+ry))
    pen.arc(box, 204, 336, fill=mix(face,"#09121e",.7), width=12)
    pen.arc(box, 204, 336, fill=mix(ink,accent,.63), width=4)
    low, high = ticks[0], ticks[-1]
    divisions = 10 if wide else 5
    for a, b in zip(ticks, ticks[1:]):
        for n in range(1, divisions):
            f = (a+(b-a)*n/divisions-low)/(high-low)
            inner = (.86 if n == 5 else .92) if wide else .90
            pen.line((point(f, inner), point(f, .98)), fill=muted, width=2)
    for tick in ticks:
        f = (tick-low)/(high-low)
        pen.line((point(f,.84),point(f,1)),fill=ink,width=4)
        pen.text(point(f,.69), f"{tick:g}", font=font, anchor="mm", fill=ink)
    image.paste(layer.resize(area.size, Image.Resampling.LANCZOS), (l,t))
