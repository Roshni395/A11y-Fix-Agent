"""The rules this version can fix, and the only attributes each may set.

Page content reaches the model, so its answer is untrusted: nothing outside this
list is ever written to the DOM.
"""

# "text" is not an attribute: it is the content of the <title> element.
ALLOWED_ATTRIBUTES = {
    "image-alt": {"alt"},
    "role-img-alt": {"aria-label", "aria-hidden"},
    "button-name": {"aria-label"},
    "link-name": {"aria-label"},
    "label": {"aria-label"},
    "select-name": {"aria-label"},
    "frame-title": {"title"},
    "html-has-lang": {"lang"},
    "document-title": {"text"},
    # Only a text colour, set without a model; see fixer/colors.py.
    "color-contrast": {"style"},
}
# Rules about images, which are classified by role before a fix is written.
IMAGE_RULES = ("image-alt", "role-img-alt")
# Rules where seeing the element helps.
VISUAL_RULES = (*IMAGE_RULES, "button-name", "link-name")
