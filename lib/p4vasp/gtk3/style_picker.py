"""Style controls for the editable structure canvas and its startup preview."""
import cairo
from p4vasp import general_settings, msg
from p4vasp.gtk3 import Gtk
from p4vasp.i18n import tr
from p4vasp.resource_data import ResourceStore
from p4vasp.structure_styles import STYLES, FINISHES, preferences


def save_canvas(view, path):
    width, height = view.get_allocated_width(), view.get_allocated_height()
    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    view.draw(cairo.Context(image))
    image.write_to_png(str(path))


def choose_png(view):
    dialog = Gtk.FileChooserDialog(title='Save view as PNG', transient_for=view.get_toplevel(),
                                   action=Gtk.FileChooserAction.SAVE)
    dialog.add_buttons(tr('Cancel'), Gtk.ResponseType.CANCEL, tr('Save'), Gtk.ResponseType.OK)
    dialog.set_current_name('structure.png')
    dialog.set_do_overwrite_confirmation(True)
    try:
        if dialog.run() == Gtk.ResponseType.OK:
            save_canvas(view, dialog.get_filename())
    except (OSError, cairo.Error) as error:
        msg().error(str(error))
    finally:
        dialog.destroy()


def style_tool(tools, view):
    from p4vasp.gtk3.icons import Icon, VIEW_ICON_SIZE
    button = Gtk.MenuButton()
    button.add(Icon('style', VIEW_ICON_SIZE))
    button.get_accessible().set_name(tr('Style'))
    button.set_relief(Gtk.ReliefStyle.NONE)
    popover = Gtk.Popover()
    button.set_popover(popover)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, margin=10)
    popover.add(box)
    item = Gtk.ToolItem()
    item.set_name('style_tool')
    item.add(button)
    tools.style_button = button
    tools.style_choices = choices = {}
    style, spheres, sticks, opacity, finish = preferences(general_settings.load())
    for key, (label, *_) in STYLES.items():
        radio = Gtk.RadioButton.new_with_label_from_widget(choices.get('classic'), tr(label))
        choices[key] = radio
        box.pack_start(radio, False, False, 0)
    choices[style].set_active(True)

    def spin(text, value, low, high):
        row = Gtk.Box(spacing=10)
        row.pack_start(Gtk.Label(label=text, xalign=0), True, True, 0)
        control = Gtk.SpinButton.new_with_range(low, high, .05)
        control.set_value(value)
        row.pack_end(control, False, False, 0)
        box.pack_start(row, False, False, 0)
        return control

    sizes = spin('Sphere scale', spheres, .15, 2.)
    widths = spin('Bond scale', sticks, .2, 3.)
    faces = spin('Face opacity', opacity, .1, 1.)
    material = Gtk.ComboBoxText()
    for key, label in FINISHES.items():
        material.append(key, tr(label))
    material.set_active_id(finish)
    box.pack_start(material, False, False, 0)
    save = Gtk.Button(label='Save view as PNG')
    def export(*_):
        popover.popdown()
        choose_png(view)
    save.connect('clicked', export)
    box.pack_start(save, False, False, 0)
    box.show_all()
    tools.style_controls = (sizes, widths, faces, material)

    def apply(reset_bonds=True):
        key = next(k for k, radio in choices.items() if radio.get_active())
        values = (key, sizes.get_value(), widths.get_value(), faces.get_value(), material.get_active_id())
        visible = view.apply_style(values)
        for spin_button in (sizes, widths):
            spin_button.get_parent().set_visible(key == 'custom')
        material.set_visible(key == 'custom')
        faces.get_parent().set_visible(key == 'polyhedra')
        button.set_tooltip_text(tr('Style') + ' · ' + tr(STYLES[key][0]))
        if reset_bonds:
            tools.bond_toggle.set_active(visible)
        return values

    def remember(*_, reset_bonds=False):
        values = apply(reset_bonds)
        if preferences(general_settings.load()) != values:
            try:
                general_settings.save(ResourceStore(), dict(zip(
                    ('structure_style', 'custom_spheres', 'custom_sticks', 'face_opacity', 'custom_finish'), values)))
            except (OSError, ValueError) as error:
                msg().error(str(error))

    def changed(radio):
        if radio.get_active():
            remember(reset_bonds=True)

    for radio in choices.values():
        radio.connect('toggled', changed)
    for control in (sizes, widths, faces):
        control.connect('value-changed', lambda *_: apply(False))
    material.connect('changed', lambda *_: apply(False))
    popover.connect('closed', remember)
    tools.apply_style = apply
    return item
