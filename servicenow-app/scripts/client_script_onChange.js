// Client Script: Validación en tiempo real | Tabla: x_snc_form_sol_solicitud | Tipo: onChange

function onChange(control, oldValue, newValue, isLoading) {
    if (isLoading || newValue === '') return;
    var fieldName = control.id || '';

    if (fieldName === 'nombre_solicitante') {
        if (newValue.trim().length > 0 && newValue.trim().length < 3)
            g_form.showFieldMsg('nombre_solicitante', 'El nombre debe tener al menos 3 caracteres.', 'error');
        else
            g_form.hideFieldMsg('nombre_solicitante', true);
    }
    if (fieldName === 'descripcion') {
        if (newValue.trim().length > 0 && newValue.trim().length < 10)
            g_form.showFieldMsg('descripcion', 'La descripción debe tener al menos 10 caracteres.', 'error');
        else
            g_form.hideFieldMsg('descripcion', true);
    }
}
