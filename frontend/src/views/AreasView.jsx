import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Mail, Edit, Plus, UserCheck, Trash2, Building2, Users, Search, Filter } from 'lucide-react';
import api from '../api';
import { EMPRESA_DOMINIO } from '../brand';

const MOCK_TENANT_ID = '00000000-0000-0000-0000-000000000001';

const INITIAL_FORM = {
  nombre_area: '',
  correo_responsable: '',
  sucursal: '',
  encargado_id: '',
  tenant_id: MOCK_TENANT_ID
};

export default function AreasView() {
  const [areas, setAreas] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showModal, setShowModal] = useState(false);
  const [editingArea, setEditingArea] = useState(null);
  const [formData, setFormData] = useState(INITIAL_FORM);

  // Filtros para asignación de encargado
  const [filterDeptOnly, setFilterDeptOnly] = useState(true);
  const [employeeSearch, setEmployeeSearch] = useState('');

  const fetchData = useCallback(async () => {
    try {
      setError('');
      const [areasRes, empRes] = await Promise.all([
        api.get(`/areas?tenant_id=${MOCK_TENANT_ID}`),
        api.get(`/empleados?tenant_id=${MOCK_TENANT_ID}`)
      ]);
      setAreas(areasRes.data);
      setEmployees(empRes.data);
    } catch (err) {
      console.error(err);
      setError('Error al cargar el catálogo de departamentos.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        nombre_area: formData.nombre_area,
        correo_responsable: formData.correo_responsable.trim() || null,
        sucursal: (formData.sucursal || '').trim() || null,
        encargado_id: formData.encargado_id || null,
        tenant_id: MOCK_TENANT_ID
      };

      if (editingArea) {
        await api.put(`/areas/${editingArea.id}`, payload);
      } else {
        await api.post('/areas', payload);
      }
      setShowModal(false);
      setEditingArea(null);
      setFormData(INITIAL_FORM);
      setEmployeeSearch('');
      await fetchData();
    } catch (err) {
      alert(err.response?.data?.detail || 'Error al guardar el departamento');
    }
  };

  const startEdit = (area) => {
    setEditingArea(area);
    setFilterDeptOnly(true);
    setEmployeeSearch('');
    setFormData({
      nombre_area: area.nombre_area,
      correo_responsable: area.correo_responsable || '',
      sucursal: area.sucursal || '',
      encargado_id: area.encargado_id || '',
      tenant_id: MOCK_TENANT_ID
    });
    setShowModal(true);
  };

  const handleDelete = async (area) => {
    if (window.confirm(`¿Estás seguro de eliminar el departamento "${area.nombre_area}"? No se podrá eliminar si tiene empleados vinculados.`)) {
      try {
        await api.delete(`/areas/${area.id}`);
        await fetchData();
      } catch (err) {
        alert(err.response?.data?.detail || 'Error al eliminar el departamento');
      }
    }
  };

  const activeEmployees = useMemo(() => employees.filter(e => e.activo), [employees]);
  const areasWithManagerCount = areas.filter(a => a.encargado_id).length;
  const activeEmployeesCount = activeEmployees.length;

  const filteredCandidates = useMemo(() => {
    return activeEmployees.filter(e => {
      if (filterDeptOnly && editingArea) {
        if (e.area_id !== editingArea.id) return false;
      }
      if (employeeSearch.trim()) {
        const query = employeeSearch.toLowerCase().trim();
        const matchName = (e.nombre_completo || '').toLowerCase().includes(query);
        const matchReloj = String(e.id_reloj || '').toLowerCase().includes(query);
        const matchPuesto = (e.puesto || '').toLowerCase().includes(query);
        if (!matchName && !matchReloj && !matchPuesto) return false;
      }
      return true;
    });
  }, [activeEmployees, filterDeptOnly, editingArea, employeeSearch]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 bg-obsidian-900 border border-obsidian-800 p-6 rounded-2xl shadow-sm">
        <div>
          <h1 className="text-2xl font-extrabold text-obsidian-50 tracking-tight">
            Departamentos y Áreas
          </h1>
          <p className="text-obsidian-400 text-sm font-medium mt-1">
            Administra las áreas operativas de la empresa, su plantilla y responsables de reportes.
          </p>
        </div>
        <button
          onClick={() => {
            setEditingArea(null);
            setFilterDeptOnly(false);
            setEmployeeSearch('');
            setFormData(INITIAL_FORM);
            setShowModal(true);
          }}
          className="w-full md:w-auto bg-gold-500 text-white dark:text-obsidian-950 px-5 py-2.5 rounded-xl flex items-center justify-center space-x-2 hover:bg-gold-600 dark:hover:bg-gold-400 transition-all shadow-md shadow-gold-500/20 font-bold text-sm"
        >
          <Plus size={18} />
          <span>Nuevo Departamento</span>
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <div className="bg-obsidian-900 p-6 rounded-2xl border border-obsidian-800 shadow-sm">
          <div className="flex justify-between items-center">
            <span className="text-obsidian-400 text-xs font-semibold uppercase tracking-wider">Total Departamentos</span>
            <div className="w-10 h-10 rounded-xl bg-gold-500/15 text-gold-500 flex items-center justify-center">
              <Building2 size={20} />
            </div>
          </div>
          <p className="font-mono tabular-nums text-3xl font-bold text-obsidian-50 mt-3">
            {areas.length}
          </p>
        </div>

        <div className="bg-obsidian-900 p-6 rounded-2xl border border-obsidian-800 shadow-sm">
          <div className="flex justify-between items-center">
            <span className="text-obsidian-400 text-xs font-semibold uppercase tracking-wider">Plantilla Activa Total</span>
            <div className="w-10 h-10 rounded-xl bg-blue-500/15 text-blue-500 flex items-center justify-center">
              <Users size={20} />
            </div>
          </div>
          <p className="font-mono tabular-nums text-3xl font-bold text-obsidian-50 mt-3">
            {activeEmployeesCount}
          </p>
        </div>

        <div className="bg-obsidian-900 p-6 rounded-2xl border border-obsidian-800 shadow-sm">
          <div className="flex justify-between items-center">
            <span className="text-obsidian-400 text-xs font-semibold uppercase tracking-wider">Áreas con Responsable</span>
            <div className="w-10 h-10 rounded-xl bg-emerald-500/15 text-emerald-500 flex items-center justify-center">
              <UserCheck size={20} />
            </div>
          </div>
          <p className="font-mono tabular-nums text-3xl font-bold text-obsidian-50 mt-3">
            {areasWithManagerCount} / {areas.length}
          </p>
        </div>
      </div>

      {/* Tabla de Áreas */}
      <div className="bg-obsidian-900 rounded-2xl border border-obsidian-800 shadow-sm overflow-hidden">
        <div className="p-6 border-b border-obsidian-800 flex justify-between items-center">
          <div>
            <h2 className="text-lg font-bold text-obsidian-50">Estructura Departamental</h2>
            <p className="text-xs text-obsidian-400 mt-0.5">Personal asignado, correo institucional y jefes de área</p>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-obsidian-200">
            <thead className="bg-obsidian-950/70 text-obsidian-400 text-xs uppercase tracking-wider border-b border-obsidian-800">
              <tr>
                <th className="px-6 py-4 font-semibold">Departamento</th>
                <th className="px-6 py-4 font-semibold">Personal</th>
                <th className="px-6 py-4 font-semibold">Responsable / Encargado</th>
                <th className="px-6 py-4 font-semibold">Correo de Notificaciones</th>
                <th className="px-6 py-4 font-semibold text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-800/60">
              {areas.map(area => {
                const assignedCount = employees.filter(e => e.area_id === area.id && e.activo).length;
                const manager = employees.find(e => e.id === area.encargado_id);

                return (
                  <tr key={area.id} className="hover:bg-obsidian-800/30 transition-colors">
                    <td className="px-6 py-4 font-bold text-obsidian-50">
                      {area.nombre_area}
                    </td>
                    <td className="px-6 py-4">
                      <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-obsidian-800 text-obsidian-300 font-mono">
                        {assignedCount} empleados
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      {manager ? (
                        <div className="flex items-center space-x-2 text-obsidian-200">
                          <UserCheck size={16} className="text-gold-500 shrink-0" />
                          <span className="font-medium">{manager.nombre_completo}</span>
                          <span className="text-xs text-obsidian-500 font-mono">({manager.puesto || `#${manager.id_reloj}`})</span>
                        </div>
                      ) : (
                        <span className="text-xs text-obsidian-500 italic">Sin encargado asignado</span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      {area.correo_responsable ? (
                        <div className="flex items-center space-x-2 text-obsidian-300 font-mono text-xs">
                          <Mail size={14} className="text-blue-400 shrink-0" />
                          <span>{area.correo_responsable}</span>
                        </div>
                      ) : (
                        <span className="text-xs text-obsidian-500 italic">No configurado</span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex items-center justify-end space-x-2">
                        <button
                          onClick={() => startEdit(area)}
                          className="p-2 bg-obsidian-950 border border-obsidian-800 text-obsidian-300 rounded-xl hover:bg-gold-500 hover:text-white dark:hover:text-obsidian-950 hover:border-gold-500 transition-all"
                          title="Editar Departamento"
                        >
                          <Edit size={15} />
                        </button>
                        <button
                          onClick={() => handleDelete(area)}
                          className="p-2 bg-obsidian-950 border border-obsidian-800 text-red-500 rounded-xl hover:bg-red-500 hover:text-white hover:border-red-500 transition-all"
                          title="Eliminar Departamento"
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal con Filtro Rápido */}
      {showModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-obsidian-900 rounded-2xl shadow-2xl border border-obsidian-800 w-full max-w-lg p-7 max-h-[90vh] overflow-y-auto">
            <h3 className="text-xl font-bold text-obsidian-50 mb-1">
              {editingArea ? `Editar: ${editingArea.nombre_area}` : 'Nuevo Departamento'}
            </h3>
            <p className="text-xs text-obsidian-400 mb-6">Configura el nombre del área y asigna a su responsable con filtro rápido.</p>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-obsidian-300 mb-1.5">
                  Nombre del Departamento
                </label>
                <input
                  required
                  type="text"
                  placeholder="Ej. CAJAS, SEGURIDAD, MESAS..."
                  className="w-full px-4 py-2.5 bg-obsidian-950 border border-obsidian-700 rounded-xl text-obsidian-50 text-sm uppercase focus:ring-2 focus:ring-gold-500 focus:outline-none transition-all placeholder-obsidian-500"
                  value={formData.nombre_area}
                  onChange={(e) => setFormData({ ...formData, nombre_area: e.target.value })}
                />
              </div>

              {/* Selector con Filtro y Buscador */}
              <div className="bg-obsidian-950 p-4 rounded-xl border border-obsidian-800 space-y-3">
                <div className="flex items-center justify-between">
                  <label className="block text-xs font-semibold text-gold-500">
                    Responsable / Encargado
                  </label>
                  {editingArea && (
                    <button
                      type="button"
                      onClick={() => setFilterDeptOnly(!filterDeptOnly)}
                      className={`text-xs px-2.5 py-1 rounded-lg border flex items-center space-x-1.5 transition-colors ${
                        filterDeptOnly
                          ? 'bg-gold-500/15 border-gold-500/40 text-gold-400 font-medium'
                          : 'bg-obsidian-900 border-obsidian-700 text-obsidian-400'
                      }`}
                      title="Alternar entre solo personal de esta área o toda la plantilla"
                    >
                      <Filter size={12} />
                      <span>{filterDeptOnly ? `Solo de ${editingArea.nombre_area}` : 'Toda la plantilla'}</span>
                    </button>
                  )}
                </div>

                <div className="relative">
                  <Search size={14} className="absolute left-3.5 top-3 text-obsidian-400" />
                  <input
                    type="text"
                    placeholder="Filtro rápido: escribe nombre, reloj o puesto..."
                    value={employeeSearch}
                    onChange={(e) => setEmployeeSearch(e.target.value)}
                    className="w-full pl-9 pr-3 py-2 bg-obsidian-900 border border-obsidian-700 rounded-lg text-obsidian-50 text-xs focus:ring-1 focus:ring-gold-500 focus:outline-none placeholder-obsidian-500"
                  />
                  {employeeSearch && (
                    <button
                      type="button"
                      onClick={() => setEmployeeSearch('')}
                      className="absolute right-2.5 top-2.5 text-xs text-obsidian-400 hover:text-obsidian-200"
                    >
                      ✕
                    </button>
                  )}
                </div>

                <select
                  className="w-full px-4 py-2.5 bg-obsidian-900 border border-obsidian-700 rounded-xl text-obsidian-50 focus:ring-2 focus:ring-gold-500 focus:outline-none transition-all text-sm"
                  value={formData.encargado_id}
                  onChange={(e) => setFormData({ ...formData, encargado_id: e.target.value })}
                >
                  <option value="">-- Sin encargado asignado --</option>
                  {filteredCandidates.map(e => (
                    <option key={e.id} value={e.id}>
                      {e.nombre_completo} (#{e.id_reloj}) {e.puesto ? `— ${e.puesto}` : ''}
                    </option>
                  ))}
                </select>
                <div className="flex justify-between items-center text-[11px] text-obsidian-400 px-1">
                  <span>{filteredCandidates.length} candidatos coincidentes</span>
                  {filterDeptOnly && editingArea && (
                    <span className="text-gold-400/90">Filtrando personal del departamento</span>
                  )}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-obsidian-400 mb-2 uppercase tracking-wider">Centro de trabajo</label>
                <input
                  type="text"
                  placeholder="Ej.: Sucursal Centro"
                  className="w-full px-4 py-3 bg-obsidian-950 border border-obsidian-700 rounded-xl text-obsidian-50 text-sm outline-none focus:ring-2 focus:ring-gold-500"
                  value={formData.sucursal}
                  onChange={(e) => setFormData({ ...formData, sucursal: e.target.value })}
                />
                <p className="text-[11px] text-obsidian-500 mt-1">Para filtrar los reportes de inspección por sucursal.</p>
              </div>

              <div>
                <label className="block text-xs font-semibold text-obsidian-300 mb-1.5">
                  Correo Institucional para Reportes (Opcional)
                </label>
                <input
                  type="email"
                  placeholder={`responsable@${EMPRESA_DOMINIO}`}
                  className="w-full px-4 py-2.5 bg-obsidian-950 border border-obsidian-700 rounded-xl text-obsidian-50 font-mono text-sm focus:ring-2 focus:ring-gold-500 focus:outline-none transition-all placeholder-obsidian-500"
                  value={formData.correo_responsable}
                  onChange={(e) => setFormData({ ...formData, correo_responsable: e.target.value })}
                />
              </div>

              <div className="flex space-x-3 pt-4">
                <button
                  type="button"
                  onClick={() => {
                    setShowModal(false);
                    setEditingArea(null);
                    setEmployeeSearch('');
                  }}
                  className="flex-1 py-3 border border-obsidian-700 rounded-xl text-obsidian-300 hover:bg-obsidian-800 transition-colors text-sm font-semibold"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="flex-1 py-3 bg-gold-500 text-white dark:text-obsidian-950 rounded-xl hover:bg-gold-600 dark:hover:bg-gold-400 transition-colors text-sm font-bold shadow-md shadow-gold-500/20"
                >
                  {editingArea ? 'Guardar Cambios' : 'Crear Departamento'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
