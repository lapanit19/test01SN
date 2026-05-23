// Client Script: Validación al enviar | Tabla: x_snc_form_sol_solicitud | Tipo: onSubmit

function onSubmit() {
    var nombre = g_form.getValue('nombre_solicitante');
    var descripcion = g_form.getValue('descripcion');
    var valido = true;

    g_form.clearMessages();
    g_form.hideFieldMsg('nombre_solicitante', true);
    g_form.hideFieldMsg('descripcion', true);

    if (!nombre || nombre.trim().length === 0) {
        g_form.showFieldMsg('nombre_solicitante', 'El nombre del solicitante es obligatorio.', 'error');
        valido = false;
    } else if (nombre.trim().length < 3) {
        g_form.showFieldMsg('nombre_solicitante', 'El nombre debe tener al menos 3 caracteres.', 'error');
        valido = false;
    }
    if (!descripcion || descripcion.trim().length === 0) {
        g_form.showFieldMsg('descripcion', 'La descripción es obligatoria.', 'error');
        valido = false;
    } else if (descripcion.trim().length < 10) {
        g_form.showFieldMsg('descripcion', 'La descripción debe tener al menos 10 caracteres.', 'error');
        valido = false;
    }
    if (!valido) {
        g_form.addErrorMessage('Por favor complete todos los campos obligatorios correctamente.');
        return false;
    }
    return true;
}
