"""Governança: autenticação preservada, gestão restrita e histórico imutável."""
import time
from dataclasses import replace

import psycopg

from erp.core.identity import AccessDenied, GoogleIdentity
from erp.core.errors import ServiceError
from erp.modules.users.service import UserService
from tests.support.database import DatabaseTestCase


class UserGovernanceTests(DatabaseTestCase):
    def setUp(self):
        self.users=UserService(self.database,[self.email],[self.email])

    def test_operator_cannot_manage_or_bypass_service(self):
        operator=UserService(self.database,[self.email],[])
        self.assertFalse(operator.current(self.identity)['administrator'])
        for action in (lambda:operator.list(self.identity),lambda:operator.save(self.identity,email='operator@example.invalid',name='Operador',profile='OPERATOR',demonstration=True)):
            with self.assertRaises(AccessDenied):action()

    def test_demo_creation_history_and_stale_update(self):
        row=self.users.save(self.identity,email='demo-edit@example.invalid',name='Demonstração',profile='OPERATOR',demonstration=True)
        self.users.save(self.identity,email=row['email'],name='Demonstração atualizada',profile='ADMIN',active=False,demonstration=True,expected_revision=row['revision'])
        self.assertEqual(len(self.users.history(self.identity,row['id'])),2)
        with self.assertRaisesRegex(ServiceError,'alterada'):
            self.users.save(self.identity,email=row['email'],name='Obsoleto',profile='OPERATOR',demonstration=True,expected_revision=row['revision'])
        with self.database.transaction() as conn:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):conn.execute('DELETE FROM erp.access_audit')

    def test_demo_never_logs_in_even_if_added_to_allowlist(self):
        email='demo-blocked@example.invalid'
        self.users.save(self.identity,email=email,name='Sem login',profile='ADMIN',demonstration=True)
        fake=GoogleIdentity('fake-claims',email,'Fictício',time.time()+300)
        with self.assertRaises(AccessDenied):UserService(self.database,[email],[email]).current(fake)

    def test_protected_admin_and_invalid_demo(self):
        with self.assertRaisesRegex(ServiceError,'protegidos'):
            self.users.save(self.identity,email=self.email,name='Bloqueio',profile='OPERATOR',active=False)
        with self.assertRaisesRegex(ServiceError,'example.invalid'):
            self.users.save(self.identity,email='fake@real.invalid',name='Inválido',profile='OPERATOR',demonstration=True)
        with self.assertRaises(AccessDenied):self.users.list(None)

    def test_deactivation_blocks_other_services_and_reactivation_restores(self):
        email='operator-real@example.invalid'
        row=self.users.save(self.identity,email=email,name='Operador',profile='OPERATOR',active=False)
        operator=GoogleIdentity('operator-real',email,'Operador',time.time()+300)
        access=UserService(self.database,[email])
        with self.assertRaises(AccessDenied):access.current(operator)
        self.users.save(self.identity,email=email,name='Operador',profile='OPERATOR',active=True,expected_revision=row['revision'])
        self.assertFalse(access.current(operator)['administrator'])
        self.assertEqual(len(self.users.history(self.identity,row['id'])),2)

    def test_ui_governance_and_bi_are_separate_from_operations(self):
        ui=self.app();ui.secrets['access']['admin_emails']=[self.email]
        ui.run();ui.button_group(key='module').set_value('Usuários e perfis').run()
        self.assertFalse(ui.exception);self.assertFalse(ui.error)
        self.assertTrue(ui.dataframe)
        ui.button_group(key='users_view').set_value('Permissões').run()
        self.assertFalse(ui.exception);self.assertTrue(ui.info)
        ui.button_group(key='module').set_value('BI').run()
        self.assertFalse(ui.exception)
        self.assertTrue(any('próxima etapa' in m.value for m in ui.info))

    def test_persisted_real_admin_does_not_require_secret_change(self):
        email='another-admin@example.invalid'
        row=self.users.save(self.identity,email=email,name='Administrador real',profile='ADMIN')
        identity=GoogleIdentity('another-admin',email,'Administrador real',time.time()+300)
        configured=UserService(self.database,[self.email,email],[])
        self.assertTrue(configured.current(identity)['administrator'])
        self.assertTrue(next(r for r in configured.list(identity) if r['email']==email)['protected'])
        with self.assertRaisesRegex(ServiceError,'protegidos'):
            UserService(self.database,[self.email,email],[self.email]).save(self.identity,email=email,name='Revogar',profile='OPERATOR',expected_revision=row['revision'])
