"""Template tags for reading a block's output into a variable."""

from django import template
from django.utils.safestring import mark_safe

register = template.Library()


class CaptureNode(template.Node):
    """
    Render a block of template and store the text in the context.

    The output is marked safe so that ``{{ }}`` does not escape it twice.
    Variables inside the block are already escaped, but literal text is
    not, so a block must hold no literal ``"``, ``<`` or ``&``.

    Attributes:
        nodelist: The nodes between the opening and closing tags.
        var_name (str): The context variable that receives the output.
    """

    def __init__(self, nodelist, var_name):
        """
        Store the nodes to render and the variable to fill.

        Args:
            nodelist: The nodes between the opening and closing tags.
            var_name (str): The context variable name.
        """
        self.nodelist = nodelist
        self.var_name = var_name

    def render(self, context):
        """
        Render the nodes silently and keep the result.

        Args:
            context: The template context.

        Returns:
            str: Always empty; the text lands in ``context[var_name]``.
        """
        # The nodelist has already escaped every variable in the block.
        # str.strip() returns a plain str, which {{ }} would escape a second
        # time, so "&" would reach the browser tab as "&amp;".
        context[self.var_name] = mark_safe(
            self.nodelist.render(context).strip()
        )
        return ""


@register.tag
def capture(parser, token):
    """
    Parse ``{% capture as name %}...{% endcapture %}``.

    base.html needs each page's title and description twice, once for the
    standard tags and once for Open Graph, and a Django block can only be
    rendered in one place. Capturing the block's output lets both uses share
    the one override a page writes.

    Args:
        parser: The template parser.
        token: The tag token.

    Returns:
        CaptureNode: The parsed node.

    Raises:
        TemplateSyntaxError: If the tag is not written ``capture as name``.
    """
    bits = token.split_contents()
    if len(bits) != 3 or bits[1] != "as":
        raise template.TemplateSyntaxError(
            "Use {% capture as name %}...{% endcapture %}."
        )
    nodelist = parser.parse(("endcapture",))
    parser.delete_first_token()
    return CaptureNode(nodelist, bits[2])
