"""Gestão administrativa auditada; não altera contas ou permissões Google."""
from psycopg.types.json import Jsonb

from erp.core.authorization import AuthorizedService
from erp.core.identity import AccessDenied
from erp.core.errors import ServiceError

PROFILES = {'ADMIN':'Administrador','OPERATOR':'Operador'}


class UserService(AuthorizedService):
    def __init__(self, database, allowed_emails, admin_emails=()):
        super().__init__(database,allowed_emails)
        self.admin_emails = frozenset(str(e).strip().lower() for e in admin_emails)

    def _is_admin(self, conn, identity):
        if identity.email in self.admin_emails:
            return True
        row = conn.execute('SELECT profile, active, demonstration FROM erp.user_access WHERE email=%s',(identity.email,)).fetchone()
        return bool(row and row['profile']=='ADMIN' and row['active'] and not row['demonstration'])

    def current(self, identity):
        with self._authorized(identity) as (conn, _):
            return {'administrator':self._is_admin(conn,identity)}

    def _require_admin(self, conn, identity):
        if not self._is_admin(conn,identity):
            raise AccessDenied('Somente administradores podem gerenciar usuários e permissões.')

    def list(self, identity, search=''):
        with self._authorized(identity) as (conn, _):
            self._require_admin(conn,identity)
            rows = conn.execute('SELECT * FROM erp.user_access ORDER BY name, id').fetchall()
            registered = {row['email']:row for row in rows}
            identities = {row['email']:row for row in conn.execute('SELECT email,name,active FROM erp.users ORDER BY id').fetchall()}
            for email in sorted(self.allowed_emails):
                if email not in registered:
                    known=identities.get(email,{})
                    rows.append({'id':None,'email':email,'name':known.get('name','Conta autorizada — aguardando primeiro acesso'),'profile':'ADMIN' if email in self.admin_emails else 'OPERATOR','active':known.get('active',True),'demonstration':False,'revision':0})
            for row in rows:
                if row['email'] in self.admin_emails:
                    row['profile']='ADMIN'
                row['google_allowed']=row['email'] in self.allowed_emails and not row['demonstration']
                row['protected']=(row['email'] in self.admin_emails or row['email']==identity.email
                                  or (row['profile']=='ADMIN' and row['google_allowed']))
            term=search.strip().casefold()
            return [r for r in rows if not term or term in (r['name']+' '+r['email']+' '+PROFILES[r['profile']]).casefold()]

    def save(self, identity, *, email, name, profile, active=True, demonstration=False, expected_revision=0):
        email=email.strip().lower(); name=name.strip()
        if not 1<=len(name)<=160 or '@' not in email or profile not in PROFILES or type(active) is not bool or type(demonstration) is not bool:
            raise ServiceError('Confira nome, e-mail, perfil e situação da conta.')
        if demonstration and not email.endswith('@example.invalid'):
            raise ServiceError('Contas fictícias devem usar o domínio @example.invalid.')
        with self._authorized(identity) as (conn, actor):
            self._require_admin(conn,identity)
            if email in self.admin_emails or email==identity.email:
                raise ServiceError('A própria conta e administradores definidos nos Secrets são protegidos contra alterações nesta tela.')
            # Serializa também a criação da mesma conta, sem recriar após cliques repetidos.
            conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',('user-access:'+email,))
            before=conn.execute('SELECT * FROM erp.user_access WHERE email=%s FOR UPDATE',(email,)).fetchone()
            if before and before['profile']=='ADMIN' and not before['demonstration'] and email in self.allowed_emails:
                raise ServiceError('Administradores reais autorizados são protegidos contra alterações nesta tela.')
            if (before['revision'] if before else 0)!=expected_revision:
                raise ServiceError('Esta conta foi alterada. Atualize a consulta antes de salvar novamente.')
            if before:
                row=conn.execute('UPDATE erp.user_access SET name=%s,profile=%s,active=%s,demonstration=%s,revision=revision+1,updated_by=%s,updated_at=now() WHERE id=%s RETURNING *',
                                 (name,profile,active,demonstration,actor,before['id'])).fetchone()
            else:
                row=conn.execute('INSERT INTO erp.user_access(email,name,profile,active,demonstration,created_by,updated_by) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *',
                                 (email,name,profile,active,demonstration,actor,actor)).fetchone()
            def snapshot(r):
                return {k:r[k] for k in ('email','name','profile','active','demonstration','revision')} if r else None
            conn.execute('INSERT INTO erp.access_audit(actor_id,access_id,before_data,after_data) VALUES (%s,%s,%s,%s)',(actor,row['id'],Jsonb(snapshot(before)),Jsonb(snapshot(row))))
            return row

    def history(self, identity, access_id):
        with self._authorized(identity) as (conn, _):
            self._require_admin(conn,identity)
            return conn.execute('SELECT a.occurred_at,u.name AS actor,a.before_data,a.after_data FROM erp.access_audit a JOIN erp.users u ON u.id=a.actor_id WHERE a.access_id=%s ORDER BY a.id DESC',(access_id,)).fetchall()
