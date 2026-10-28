-- Optional DBA installation, NOT run automatically by the application.
-- Do not grant the application SUPER or change log_bin_trust_function_creators
-- merely to install these. Use an appropriately privileged DBA session.
CREATE TRIGGER nexora_admission_history_update BEFORE UPDATE ON admission_history
FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='History records are immutable';
CREATE TRIGGER nexora_admission_history_delete BEFORE DELETE ON admission_history
FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='History records are immutable';
CREATE TRIGGER nexora_inquiry_history_update BEFORE UPDATE ON inquiry_history
FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='History records are immutable';
CREATE TRIGGER nexora_inquiry_history_delete BEFORE DELETE ON inquiry_history
FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='History records are immutable';
