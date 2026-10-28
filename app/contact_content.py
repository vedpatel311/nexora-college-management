"""Escape configurable public contact information; never imply placeholder inbox delivery."""
from html import escape

def render_contact_details(settings):
    safe=lambda value:escape(str(value or ''),quote=True)
    parts=[]
    for key,label in [('address','Campus address'),('email','Email'),('office_hours','Office hours'),('phone','Phone')]:
        value=settings.get(key,'').strip()
        if not value:continue
        content=safe(value)
        if key=='email' and '@' in value and not any(c in value for c in '\r\n'):
            content='<a href="mailto:'+safe(value)+'">'+safe(value)+'</a>'
        parts.append('<div class="contact-detail"><h3>'+label+'</h3><p>'+content+'</p></div>')
    if not parts:parts.append('<p>Use the inquiry form to contact the admissions team.</p>')
    if settings.get('contact_note'):parts.append('<p class="contact-disclosure">'+safe(settings['contact_note'])+'</p>')
    return ''.join(parts)
